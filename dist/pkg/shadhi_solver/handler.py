import base64
import json
from collections import defaultdict
from typing import Any

from pydantic import ValidationError

from .models import SolveRequest
from .solver import solve_seating

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
}


def _response(status_code: int, body: dict[str, Any] | str) -> dict[str, Any]:
    payload = body if isinstance(body, str) else json.dumps(body)
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": payload,
    }


def _extract_request(event: dict[str, Any]) -> SolveRequest:
    """Parse and validate a SolveRequest from API Gateway or Step Functions input."""
    if "normalized_request" in event:
        return SolveRequest.model_validate(event["normalized_request"])

    raw_payload: Any = event.get("body", event.get("request", event))
    if raw_payload is None:
        raise ValueError("Request body is required")

    if event.get("isBase64Encoded") and isinstance(raw_payload, str):
        raw_payload = base64.b64decode(raw_payload).decode("utf-8")

    if isinstance(raw_payload, str):
        return SolveRequest.model_validate_json(raw_payload)
    if isinstance(raw_payload, dict):
        return SolveRequest.model_validate(raw_payload)

    raise ValueError("Request payload must be a JSON object or string")


def validate_and_normalize_handler(
    event: dict[str, Any], context: Any = None
) -> dict[str, Any]:
    """Step Functions state 1: validate schema, check capacity feasibility, and build lookups."""
    req = _extract_request(event)

    guest_index = {g.id: i for i, g in enumerate(req.guests)}
    table_index = {t.id: j for j, t in enumerate(req.tables)}
    table_capacities = {t.id: t.capacity for t in req.tables}
    total_capacity = sum(t.capacity for t in req.tables)

    fixed_counts: dict[str, int] = defaultdict(int)
    fixed_assignments: dict[str, str] = {}
    for g in req.guests:
        if g.fixed_table_id is not None:
            fixed_counts[g.fixed_table_id] += 1
            fixed_assignments[g.id] = g.fixed_table_id

    zone_tables: dict[str, list[str]] = defaultdict(list)
    for t in req.tables:
        zone_tables[t.zone].append(t.id)

    feasibility_errors: list[str] = []
    if len(req.guests) > total_capacity:
        feasibility_errors.append(
            f"Guest count ({len(req.guests)}) exceeds total capacity ({total_capacity})"
        )
    for table_id, count in fixed_counts.items():
        cap = table_capacities[table_id]
        if count > cap:
            feasibility_errors.append(
                f"Table '{table_id}' has {count} pinned guests exceeding capacity {cap}"
            )

    feasible = len(feasibility_errors) == 0
    return {
        "status": "validated" if feasible else "infeasible",
        "feasible": feasible,
        "feasibility_errors": feasibility_errors,
        "normalized_request": req.model_dump(mode="json"),
        "lookups": {
            "guest_index": guest_index,
            "table_index": table_index,
            "table_capacities": table_capacities,
            "fixed_assignments": fixed_assignments,
            "zone_tables": dict(zone_tables),
            "guest_count": len(req.guests),
            "table_count": len(req.tables),
            "total_capacity": total_capacity,
        },
    }


def optimize_seating_handler(
    event: dict[str, Any], context: Any = None
) -> dict[str, Any]:
    """Step Functions state 2: run O(1) Simulated Annealing solver and format response."""
    req = _extract_request(event)
    result = solve_seating(req)
    return result.model_dump(mode="json")


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """HTTP API Gateway handler supporting /health and /solve with CORS."""
    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "POST"
    ).upper()
    path = event.get("rawPath") or event.get("path") or "/solve"

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    if method == "GET" and path.endswith("/health"):
        return _response(200, {"status": "healthy", "service": "shadhi-solver"})

    if method != "POST":
        return _response(405, {"error": f"Method {method} not allowed"})

    if "body" not in event or event.get("body") is None:
        return _response(400, {"error": "Request body is required"})

    try:
        validated = validate_and_normalize_handler(event, context)
        result = optimize_seating_handler(validated, context)
        return _response(200, result)
    except ValidationError as exc:
        # Distinguish malformed JSON from schema validation errors
        errors = exc.errors()
        if errors and errors[0].get("type") == "json_invalid":
            return _response(400, {"error": "Malformed JSON payload", "details": errors})
        return _response(422, {"error": "Invalid request payload", "details": errors})
    except ValueError as exc:
        return _response(400, {"error": str(exc)})
    except Exception as exc:  # pragma: no cover - defensive fallback
        return _response(500, {"error": f"Internal solver error: {exc}"})
