import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from starlette.exceptions import HTTPException

load_dotenv()
SERVICE = Path(__file__).resolve().parents[1].name
REGISTRY = CollectorRegistry()
LABELS = ("method", "route", "status")
REQUESTS = Counter("libraflow_http_requests", "HTTP request count", LABELS, registry=REGISTRY)
DURATION = Histogram("libraflow_http_duration_seconds", "HTTP request duration", LABELS, registry=REGISTRY)
ERRORS = Counter("libraflow_http_errors", "HTTP errors", LABELS, registry=REGISTRY)
DEPENDENCIES = Counter("libraflow_dependency_failures", "Dependency failures", ("dependency",), registry=REGISTRY)
Gauge("libraflow_app_info", "Application information", ("service",), registry=REGISTRY).labels(SERVICE).set(1)

logger = logging.getLogger(SERVICE)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO))
    logger.propagate = False


def log(message, level=logging.INFO, **fields):
    logger.log(level, json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(), "level": logging.getLevelName(level).lower(),
        "service": SERVICE, "message": message, **fields,
    }))


def required(name):
    value = os.getenv(name)
    if not value or "REPLACE_" in value:
        raise RuntimeError(f"Configure {name}")
    return value


def positive_int(name, default, maximum):
    value = int(os.getenv(name, str(default)))
    if not 1 <= value <= maximum:
        raise RuntimeError(f"Invalid {name}")
    return value


def get_public_key():
    path = os.getenv("JWT_PUBLIC_KEY_FILE")
    pem = Path(path).read_bytes() if path else required("JWT_PUBLIC_KEY").replace("\\n", "\n").encode()
    key = load_pem_public_key(pem)
    if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
        raise RuntimeError("Configure an RSA public key of at least 2048 bits")
    return key


class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        self.message = message


def ok(data, status=200):
    if status == 200:
        return {"success": True, "data": data}
    return JSONResponse({"success": True, "data": data}, status)


def page(data, total, number, limit):
    return {
        "success": True, "data": data,
        "pagination": {"page": number, "limit": limit, "total": total, "total_pages": (total + limit - 1) // limit},
    }


bearer = HTTPBearer(auto_error=False)


def actor(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    try:
        if not credentials:
            raise ValueError()
        claims = jwt.decode(
            credentials.credentials, request.app.state.public_key, algorithms=["RS256"],
            issuer=os.getenv("JWT_ISSUER", "libraflow"), audience=os.getenv("JWT_AUDIENCE", "libraflow-web"),
            options={"require": ["sub", "iss", "aud", "iat", "exp", "role"]},
        )
        if claims["role"] not in {"MEMBER", "LIBRARIAN"}:
            raise ValueError()
        return {"id": UUID(claims["sub"]), "role": claims["role"]}
    except (jwt.InvalidTokenError, ValueError, TypeError) as error:
        raise ApiError(401, "UNAUTHENTICATED", "Sign in to continue.") from error


def librarian(user=Depends(actor)):
    if user["role"] != "LIBRARIAN":
        raise ApiError(403, "FORBIDDEN", "Librarian access is required.")
    return user


def create_api(lifespan, unavailable_errors):
    app = FastAPI(title="LibraFlow " + SERVICE, version="1.0.0", lifespan=lifespan)
    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    app.add_middleware(CORSMiddleware, allow_origins=[item.strip() for item in origins.split(",")],
                       allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Correlation-ID"],
                       expose_headers=["X-Request-ID", "X-Correlation-ID"])

    def failure(request, status, code, message):
        return JSONResponse({
            "success": False, "error": {"code": code, "message": message, "request_id": request.state.request_id},
        }, status)

    @app.exception_handler(ApiError)
    async def api_error(request, error):
        return failure(request, error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error):
        field = ".".join(str(part) for part in error.errors()[0]["loc"][1:]) if error.errors() else ""
        return failure(request, 422, "VALIDATION_ERROR", f"Check the value for {field}." if field else "Check the request values.")

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        return failure(request, error.status_code, "HTTP_ERROR", str(error.detail))

    async def unavailable(request, _error):
        DEPENDENCIES.labels("database").inc()
        return failure(request, 503, "DATABASE_UNAVAILABLE", "The database is temporarily unavailable.")

    for error_type in unavailable_errors:
        app.add_exception_handler(error_type, unavailable)

    @app.middleware("http")
    async def observe(request, call_next):
        started = time.monotonic()
        request.state.request_id = str(uuid4())
        try:
            request.state.correlation_id = str(UUID(request.headers.get("x-correlation-id", "")))
        except ValueError:
            request.state.correlation_id = request.state.request_id
        try:
            response = await call_next(request)
        except Exception as error:
            log("unhandled request error", level=logging.ERROR, error_type=type(error).__name__,
                request_id=request.state.request_id, correlation_id=request.state.correlation_id)
            response = failure(request, 500, "INTERNAL_ERROR", "Something went wrong.")
        elapsed = time.monotonic() - started
        route = getattr(request.scope.get("route"), "path", "unmatched")
        labels = (request.method, route, str(response.status_code))
        REQUESTS.labels(*labels).inc()
        DURATION.labels(*labels).observe(elapsed)
        if response.status_code >= 400:
            ERRORS.labels(*labels).inc()
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Correlation-ID"] = request.state.correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        log("request completed", request_id=request.state.request_id, correlation_id=request.state.correlation_id,
            route=route, duration_ms=round(elapsed * 1000, 2), status_code=response.status_code)
        return response

    @app.get("/health/live", tags=["Health"])
    def live():
        return {"status": "live", "service": SERVICE}

    @app.get("/metrics", tags=["Health"], response_class=Response)
    def metrics():
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return app
