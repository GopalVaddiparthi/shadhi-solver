import json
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


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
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

    raw_body = event.get("body")
    if raw_body is None:
        return _response(400, {"error": "Request body is required"})

    if event.get("isBase64Encoded"):
        import base64
        raw_body = base64.b64decode(raw_body).decode("utf-8")

    try:
        req = (
            SolveRequest.model_validate_json(raw_body)
            if isinstance(raw_body, str)
            else SolveRequest.model_validate(raw_body)
        )
    except ValidationError as exc:
        return _response(422, {"error": "Invalid request payload", "details": exc.errors()})
    except Exception as exc:
        return _response(400, {"error": f"Malformed JSON: {exc}"})

    result = solve_seating(req)
    return _response(200, result.model_dump_json())
