import base64
import json

from shadhi_solver.handler import (
    CORS_HEADERS,
    lambda_handler,
    optimize_seating_handler,
    validate_and_normalize_handler,
)


def _sample_payload() -> dict:
    return {
        "guests": [
            {"id": "G1", "name": "Aarav", "side": "bride", "family": "Sharma", "vip": True},
            {"id": "G2", "name": "Rohan", "side": "groom", "group": "Verma"},
        ],
        "tables": [
            {"id": "T1", "name": "Mandap 1", "capacity": 2, "zone": "mandap_front"},
            {"id": "T2", "name": "Family 1", "capacity": 2, "zone": "family_wing"},
        ],
        "constraints": [
            {
                "id": "R1",
                "type": "must_separate",
                "guest_a": "G1",
                "guest_b": "G2",
                "reason": "Keep separate",
            }
        ],
    }


def test_health_and_cors_options():
    health = lambda_handler({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/health"})
    assert health["statusCode"] == 200
    assert health["headers"] == CORS_HEADERS
    assert json.loads(health["body"]) == {"status": "healthy", "service": "shadhi-solver"}

    options = lambda_handler({"requestContext": {"http": {"method": "OPTIONS"}}, "rawPath": "/solve"})
    assert options["statusCode"] == 200
    assert options["headers"] == CORS_HEADERS


def test_step_functions_handlers_pipeline():
    payload = _sample_payload()
    validated = validate_and_normalize_handler(payload)

    assert validated["status"] == "validated"
    assert validated["feasible"] is True
    assert validated["lookups"]["guest_count"] == 2
    assert validated["lookups"]["table_count"] == 2
    assert validated["lookups"]["total_capacity"] == 4
    assert validated["lookups"]["zone_tables"]["mandap_front"] == ["T1"]

    result = optimize_seating_handler(validated)
    assert result["status"] == "optimal"
    assert result["hard_violations"] == 0
    assert "affinity_score" in result
    assert "solve_time_ms" in result
    assert len(result["assignments"]) == 2


def test_validate_and_normalize_infeasible_capacity():
    payload = {
        "guests": [{"id": f"G{i}", "name": f"Guest {i}"} for i in range(4)],
        "tables": [{"id": "T1", "name": "Table 1", "capacity": 2}],
    }
    validated = validate_and_normalize_handler(payload)
    assert validated["status"] == "infeasible"
    assert validated["feasible"] is False
    assert len(validated["feasibility_errors"]) == 1


def test_solve_endpoint_valid_base64_and_errors():
    payload = _sample_payload()

    # Standard POST /solve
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

    # Base64-encoded body
    encoded = base64.b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")
    b64_res = lambda_handler(
        {
            "httpMethod": "POST",
            "path": "/solve",
            "isBase64Encoded": True,
            "body": encoded,
        }
    )
    assert b64_res["statusCode"] == 200

    # Missing body -> 400
    missing = lambda_handler({"httpMethod": "POST", "path": "/solve"})
    assert missing["statusCode"] == 400

    # Malformed JSON -> 400
    malformed = lambda_handler({"httpMethod": "POST", "path": "/solve", "body": "{bad json"})
    assert malformed["statusCode"] == 400

    # Schema validation error -> 422
    bad_schema = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": "/solve",
            "body": '{"guests": "not-a-list"}',
        }
    )
    assert bad_schema["statusCode"] == 422
    assert "details" in json.loads(bad_schema["body"])
