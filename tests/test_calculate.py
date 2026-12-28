import pytest
from main import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize(
    "field,value",
    [
        ("weight", "nan"),
        ("weight", "inf"),
        ("weight", "-inf"),
        ("weight", "1e400"),
        ("weight", float("inf")),
        ("current_drinks", "nan"),
        ("current_drinks", "inf"),
        ("current_drinks", float("inf")),
        pytest.param("current_drinks", 10**400, id="drinks-int-too-big-for-float"),
        pytest.param("weight", 10**400, id="weight-int-too-big-for-float"),
        pytest.param("current_drinks", 10**309, id="drinks-int-past-float-max"),
        pytest.param("weight", 1e306, id="weight-overflows-in-math"),
        pytest.param("current_drinks", 10**308, id="drinks-overflows-in-math"),
    ],
)
def test_nonfinite_numbers_rejected(client, field, value):
    """NaN, infinity and values that overflow to infinity return 400."""
    body = {"weight": 70, "gender": "male", "current_drinks": 0}
    body[field] = value
    response = client.post("/api/calculate", json=body)
    assert response.status_code == 400


def test_finite_input_still_calculates(client):
    """A normal finite request still returns 200 with finite numbers."""
    response = client.post(
        "/api/calculate",
        json={"weight": 70, "gender": "male", "current_drinks": 0},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["drinks_to_reach_target"] == 3.4


@pytest.mark.parametrize(
    "field,value",
    [
        ("weight", None),
        ("weight", [1]),
        ("current_drinks", None),
        ("current_drinks", {"a": 1}),
    ],
)
def test_wrong_type_numbers_return_400(client, field, value):
    """null, lists and objects in weight or current_drinks return 400."""
    body = {"weight": 70, "gender": "male", "current_drinks": 0}
    body[field] = value
    response = client.post("/api/calculate", json=body)
    assert response.status_code == 400


@pytest.mark.parametrize(
    "raw",
    ["[1]", '"text"', "{bad json", "null"],
)
def test_malformed_body_returns_400(client, raw):
    """A body that is not a JSON object returns 400, not 500."""
    response = client.post("/api/calculate", data=raw, content_type="application/json")
    assert response.status_code == 400


def test_deeply_nested_body_returns_400(client):
    """Nesting past the parser's recursion limit returns 400, not 500."""
    response = client.post(
        "/api/calculate",
        data="[" * 100000,
        content_type="application/json",
    )
    assert response.status_code == 400
