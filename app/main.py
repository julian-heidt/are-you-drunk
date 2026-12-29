import hashlib
import logging
import math
import os
import secrets
import time

import calculator
import telemetry
from flask import Flask, jsonify, render_template, request
from opentelemetry import metrics, trace
from pythonjsonlogger import jsonlogger

# --- Structured Logging Setup ---
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
logHandler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter(
    fmt="%(asctime)s %(levelname)s %(name)s %(message)s %(otelTraceID)s %(otelSpanID)s %(otelServiceName)s"
)
logHandler.setFormatter(formatter)
logger.addHandler(logHandler)

# --- Flask Application Initialization ---
app = Flask(__name__)

# --- OpenTelemetry Setup ---
telemetry.setup(app)
tracer = trace.get_tracer(__name__)
meter = metrics.get_meter(__name__)

# Genders the API accepts, also the only values used as metric labels
ALLOWED_GENDERS = ["male", "female", "other"]

# Custom business metrics
calculation_counter = meter.create_counter(
    "calculations", description="Total calculations performed"
)

calculation_duration = meter.create_histogram(
    "calculation.duration", unit="s", description="Time spent on calculations"
)

drinks_recommended = meter.create_histogram(
    "drinks.recommended",
    description="Number of drinks recommended",
    explicit_bucket_boundaries_advisory=[0, 1, 2, 3, 5, 10, 15, 20],
)

user_weight_gauge = meter.create_histogram(
    "user.weight",
    unit="kg",
    description="User weights in kg",
    explicit_bucket_boundaries_advisory=[40, 50, 60, 70, 80, 90, 100, 120, 150],
)

span_duration_metric = meter.create_histogram(
    "span.duration",
    unit="s",
    description="Duration of individual operations",
    explicit_bucket_boundaries_advisory=[
        0.001,
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.25,
        0.5,
        1.0,
        2.5,
        5.0,
    ],
)

logger.info("Application initialized with observability")


# --- Content-hashed static URLs ---
# The hash changes when the file changes, so a deploy gives browsers and
# Cloudflare a new URL instead of a stale cached copy.
def static_file_hash(folder, filename):
    """Return the first 12 hex digits of the sha256 of a static file."""
    with open(os.path.join(folder, filename), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


@app.url_defaults
def add_static_hash(endpoint, values):
    """Add ?v=<hash of the file> to every url_for('static', ...) URL."""
    if endpoint == "static" and "filename" in values:
        path = os.path.join(app.static_folder, values["filename"])
        if os.path.isfile(path):
            values["v"] = static_file_hash(app.static_folder, values["filename"])


@app.after_request
def no_store_stale_static(response):
    """Keep caches from storing a stale or missing static file.

    During a rolling deploy an old task can answer ?v=<new hash> with old
    bytes. A 404 for a static file is also never cached.
    """
    if request.endpoint != "static":
        return response
    filename = request.view_args.get("filename", "")
    path = os.path.join(app.static_folder, filename)
    if response.status_code == 404 or not os.path.isfile(path):
        no_store = True
    else:
        no_store = "v" in request.args and request.args["v"] != static_file_hash(
            app.static_folder, filename
        )
    if no_store:
        response.headers["Cache-Control"] = "no-store"
    return response


# --- Security Headers ---
# Cloudflare reads the nonce from this header and adds it to the script it
# injects, so the nonce must be fresh per response.
@app.after_request
def set_security_headers(response):
    nonce = secrets.token_urlsafe(16)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# --- Frontend Routes ---
@app.route("/")
def index():
    """Serve the main web application"""
    return render_template("index.html")


@app.route("/privacy")
def privacy():
    """Serve the privacy page"""
    return render_template("privacy.html")


@app.route("/favicon.ico")
def favicon():
    """Handle favicon requests"""
    return "", 204


# --- Health Check ---
@app.route("/health")
def health():
    """Health check endpoint"""
    return jsonify({"status": "healthy", "service": "are-you-drunk-yet"}), 200


@app.route("/test")
def test():
    """Simple test endpoint to generate metrics"""
    return jsonify({"message": "Test endpoint", "timestamp": time.time()}), 200


# --- API Endpoints ---
@app.route("/api/calculate", methods=["POST"])
def calculate_api():
    """Calculate BAC and provide recommendations"""
    request_start_time = time.time()

    with tracer.start_as_current_span("calculate_request") as span:
        try:
            # Parse request data
            try:
                data = request.get_json(silent=True)
            except RecursionError:
                return jsonify({"error": "Request body is nested too deeply"}), 400
            if not isinstance(data, dict):
                return jsonify({"error": "Request body must be a JSON object"}), 400
            if not data:
                return jsonify({"error": "No data provided"}), 400

            try:
                weight = float(data.get("weight", 0))
                gender = data.get("gender", "")
                current_drinks = int(data.get("current_drinks", 0))
                # Ints past the float range raise OverflowError here. Results
                # are checked for finiteness below.
                float(current_drinks)
            except (OverflowError, TypeError):
                return jsonify(
                    {"error": "Weight and current drinks must be finite numbers"}
                ), 400

            # Validate input. NaN and infinity pass a plain <= 0 check and would
            # produce NaN in the response, which is not valid JSON.
            if not math.isfinite(weight) or weight <= 0:
                return jsonify(
                    {"error": "Weight must be a finite number greater than 0"}
                ), 400
            if gender not in ALLOWED_GENDERS:
                return jsonify({"error": "Invalid gender"}), 400
            if current_drinks < 0:
                return jsonify({"error": "Current drinks cannot be negative"}), 400

            # Add span attributes
            span.set_attribute("user.weight", weight)
            span.set_attribute("user.gender", gender)
            span.set_attribute("user.current_drinks", current_drinks)

            logger.info(
                "Received calculation request",
                extra={
                    "weight": weight,
                    "gender": gender,
                    "current_drinks": current_drinks,
                },
            )

            # Business logic with timing and tracing
            with tracer.start_as_current_span(
                "calculate_drinks_to_target"
            ) as calc_span:
                calc_start = time.time()
                drinks_to_target = calculator.calculate_drinks_to_target_bac(
                    weight, gender, current_drinks
                )
                calc_duration = time.time() - calc_start
                calculation_duration.record(
                    calc_duration, {"operation": "drinks_to_target"}
                )
                span_duration_metric.record(
                    calc_duration,
                    {"span_name": "calculate_drinks_to_target", "status": "success"},
                )
                calc_span.set_attribute("result.drinks_to_target", drinks_to_target)

            with tracer.start_as_current_span("calculate_time_to_sober") as sober_span:
                calc_start = time.time()
                time_to_sober = calculator.calculate_time_to_sober(
                    current_drinks, weight, gender
                )
                calc_duration = time.time() - calc_start
                calculation_duration.record(
                    calc_duration, {"operation": "time_to_sober"}
                )
                span_duration_metric.record(
                    calc_duration,
                    {"span_name": "calculate_time_to_sober", "status": "success"},
                )
                sober_span.set_attribute("result.time_to_sober", time_to_sober)

            # Finite inputs can still overflow during the arithmetic (e.g. a
            # weight near 1e306), and the response must not carry Infinity.
            if not math.isfinite(drinks_to_target) or not math.isfinite(time_to_sober):
                return jsonify({"error": "Input is out of range"}), 400

            # Record business metrics
            calculation_counter.add(1, {"gender": gender, "result_type": "success"})
            drinks_recommended.record(drinks_to_target)
            user_weight_gauge.record(weight)

            # Add results to main span
            span.set_attribute("result.drinks_to_target", drinks_to_target)
            span.set_attribute("result.time_to_sober", time_to_sober)

            response_data = {
                "drinks_to_reach_target": drinks_to_target,
                "time_to_sober": time_to_sober,
            }

            logger.info("Calculation successful", extra={"result": response_data})
            return jsonify(response_data)

        except ValueError as e:
            error_msg = f"Invalid input data: {e!s}"
            logger.error(error_msg)
            calculation_counter.add(
                1,
                {
                    "gender": (gender if gender in ALLOWED_GENDERS else "invalid")
                    if "gender" in locals()
                    else "unknown",
                    "result_type": "validation_error",
                },
            )
            span.record_exception(e)
            span.set_status(trace.Status(trace.StatusCode.ERROR, error_msg))
            return jsonify({"error": error_msg}), 400

        except Exception as e:
            error_msg = "An internal server error occurred"
            logger.exception("Calculation error")
            calculation_counter.add(
                1,
                {
                    "gender": (gender if gender in ALLOWED_GENDERS else "invalid")
                    if "gender" in locals()
                    else "unknown",
                    "result_type": "server_error",
                },
            )
            span.record_exception(e)
            span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
            return jsonify({"error": error_msg}), 500

        finally:
            # Record total request duration
            total_duration = time.time() - request_start_time
            calculation_duration.record(total_duration, {"operation": "total_request"})
            span_duration_metric.record(
                total_duration, {"span_name": "total_request", "status": "completed"}
            )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_ENV") == "development"

    # Log all registered routes for debugging
    logger.info("Registered routes:")
    for rule in app.url_map.iter_rules():
        logger.info(f"  {rule.rule} -> {rule.endpoint} [{', '.join(rule.methods)}]")

    logger.info(f"Starting Flask application on port {port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
