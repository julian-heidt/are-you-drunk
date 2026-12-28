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
    ],
)
def test_nonfinite_numbers_rejected(client, field, value):
    """NaN and infinity on weight or current_drinks return 400, not NaN JSON."""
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
