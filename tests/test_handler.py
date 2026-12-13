import json
from shadhi_solver.handler import lambda_handler


def test_health_endpoint():
    res = lambda_handler({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/health"})
    assert res["statusCode"] == 200
    assert json.loads(res["body"])["status"] == "healthy"


def test_solve_endpoint_valid_and_invalid():
    payload = {
        "guests": [
            {"id": "G1", "name": "Aarav", "group": "Bride"},
            {"id": "G2", "name": "Rohan", "group": "Groom"},
        ],
        "tables": [
            {"id": "T1", "name": "Table 1", "capacity": 2},
            {"id": "T2", "name": "Table 2", "capacity": 2},
        ],
        "must_separate": [{"guest_a": "G1", "guest_b": "G2"}],
    }
    res = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": "/solve",
            "body": json.dumps(payload),
        }
    )
    assert res["statusCode"] == 200
    data = json.loads(res["body"])
    assert data["status"] == "optimal"
    assert data["hard_violations"] == 0

    bad = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": "/solve",
            "body": '{"guests": "not-a-list"}',
        }
    )
    assert bad["statusCode"] == 422
