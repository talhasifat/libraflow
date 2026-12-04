from contextlib import asynccontextmanager
from threading import Event, Thread
from typing import Annotated, Literal
from uuid import UUID

import os
from urllib.parse import urlparse

from fastapi import Depends, Header, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError, TimeoutError
from starlette.concurrency import run_in_threadpool

from .api import ApiError, DEPENDENCIES, SERVICE, actor, create_api, get_public_key, librarian, ok, page, positive_int, required
from .database import Loan, OutboxEvent, create_sessions, now
from .dependencies import Clients
from .messaging import Publisher, reconcile
from .workflows import Workflows, view

BASE = "/api/v1/loans"
BookId = Annotated[str, StringConstraints(pattern=r"^[a-fA-F0-9]{24}$")]
Status = Literal["PENDING", "ACTIVE", "RETURN_PENDING", "RETURNED", "FAILED"]
Page = Annotated[int, Query(ge=1, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


class BorrowBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    book_id: BookId


def service_url(name, fallback):
    value = os.getenv(name, fallback)
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        raise RuntimeError(f"Configure a valid {name}")
    return value


@asynccontextmanager
async def lifespan(app):
    app.state.public_key = get_public_key()
    token = required("INTERNAL_SERVICE_TOKEN")
    if len(token) < 32:
        raise RuntimeError("INTERNAL_SERVICE_TOKEN requires at least 32 characters")
    timeout = float(os.getenv("HTTP_TIMEOUT_SECONDS", "3"))
    if not 0.1 <= timeout <= 5:
        raise RuntimeError("HTTP_TIMEOUT_SECONDS must be between 0.1 and 5")
    limit = positive_int("MAX_ACTIVE_LOANS", 3, 100)
    duration = positive_int("LOAN_DURATION_DAYS", 14, 365)
    user_url = service_url("USER_SERVICE_URL", "http://127.0.0.1:3001")
    book_url = service_url("BOOK_SERVICE_URL", "http://127.0.0.1:3002")
    engine, sessions = create_sessions(required("DATABASE_URL"))
    publisher = Publisher(required("RABBITMQ_URL"), sessions)
    clients = Clients(user_url, book_url, token, timeout)
    workflows = Workflows(sessions, clients, limit, duration)
    app.state.sessions = sessions
    app.state.workflows = workflows
    app.state.publisher = publisher
    stop = Event()
    workers = [
        Thread(target=reconcile, name="reconciliation", args=(workflows, stop), daemon=True),
        Thread(target=publisher.run, name="outbox", args=(stop,), daemon=True),
    ]
    for worker in workers:
        worker.start()
    try:
        yield
    finally:
        stop.set()
        for worker in workers:
            await run_in_threadpool(worker.join, 25)
        clients.close()
        engine.dispose()


app = create_api(lifespan, (OperationalError, TimeoutError))


@app.get("/health/ready", tags=["Health"])
def ready(request: Request):
    checks = {"database": "up", "rabbitmq": "up" if request.app.state.publisher.ready else "degraded"}
    try:
        with request.app.state.sessions() as db:
            # Check the migrated schema as well as connectivity.
            db.execute(select(Loan.id).limit(1))
            db.execute(select(OutboxEvent.id).limit(1))
    except SQLAlchemyError:
        checks["database"] = "down"
        DEPENDENCIES.labels("database").inc()
    healthy = checks["database"] == "up"
    return JSONResponse({"status": "ready" if healthy else "not_ready", "service": SERVICE, "checks": checks},
                        200 if healthy else 503)


@app.post(BASE + "/borrow", status_code=201, responses={200: {"description": "Idempotent replay"}, 202: {"description": "Reservation pending"}}, tags=["Loans"])
def borrow(request: Request, response: Response, body: BorrowBody,
           key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[!-~]+$")],
           user=Depends(actor)):
    loan, status = request.app.state.workflows.borrow(user, body.book_id.lower(), key, request.state.correlation_id)
    response.status_code = status
    return ok(jsonable_encoder(view(loan)))


@app.post(BASE + "/{loan_id}/return", responses={202: {"description": "Inventory release pending"}}, tags=["Loans"])
def return_loan(loan_id: UUID, request: Request, user=Depends(actor)):
    loan, status = request.app.state.workflows.return_book(loan_id, user, request.state.correlation_id)
    return ok(jsonable_encoder(view(loan)), status)


def listing(request, filters, number, limit):
    with request.app.state.sessions() as db:
        total = db.scalar(select(func.count()).select_from(Loan).where(*filters))
        loans = db.scalars(select(Loan).where(*filters).order_by(Loan.created_at.desc(), Loan.id)
                           .offset((number - 1) * limit).limit(limit))
        return page([view(loan) for loan in loans], total, number, limit)


def summary(request, owner=None):
    filters = [] if owner is None else [Loan.user_id == owner]
    with request.app.state.sessions() as db:
        active, overdue, returned = db.execute(select(
            func.count().filter(Loan.status == "ACTIVE"),
            func.count().filter(Loan.status == "ACTIVE", Loan.due_at < now()),
            func.count().filter(Loan.status == "RETURNED"),
        ).where(*filters)).one()
    return ok({"active": active, "overdue": overdue, "returned": returned})


@app.get(BASE + "/me/summary", tags=["Loans"])
def my_summary(request: Request, user=Depends(actor)):
    return summary(request, user["id"])


@app.get(BASE + "/summary", tags=["Librarian"])
def library_summary(request: Request, _user=Depends(librarian)):
    return summary(request)


@app.get(BASE + "/me", tags=["Loans"])
def my_loans(request: Request, page: Page = 1, limit: Limit = 20,
             status: Status | None = None, overdue: bool = False, user=Depends(actor)):
    filters = [Loan.user_id == user["id"]]
    if status:
        filters.append(Loan.status == status)
    if overdue:
        filters.extend([Loan.status == "ACTIVE", Loan.due_at < now()])
    return listing(request, filters, page, limit)


@app.get(BASE + "/overdue", tags=["Librarian"])
def overdue_loans(request: Request, page: Page = 1, limit: Limit = 20,
                  user_id: UUID | None = None, book_id: BookId | None = None, _user=Depends(librarian)):
    filters = [Loan.status == "ACTIVE", Loan.due_at < now()]
    if user_id:
        filters.append(Loan.user_id == user_id)
    if book_id:
        filters.append(Loan.book_id == book_id.lower())
    return listing(request, filters, page, limit)


@app.get(BASE, tags=["Librarian"])
def all_loans(request: Request, page: Page = 1, limit: Limit = 20, status: Status | None = None,
              user_id: UUID | None = None, book_id: BookId | None = None,
              search: Annotated[str, Query(max_length=200)] = "", _user=Depends(librarian)):
    filters = []
    if status:
        filters.append(Loan.status == status)
    if user_id:
        filters.append(Loan.user_id == user_id)
    if book_id:
        filters.append(Loan.book_id == book_id.lower())
    if search.strip():
        filters.append(Loan.book_title.icontains(search.strip(), autoescape=True))
    return listing(request, filters, page, limit)


@app.get(BASE + "/{loan_id}", tags=["Loans"])
def loan_details(loan_id: UUID, request: Request, user=Depends(actor)):
    with request.app.state.sessions() as db:
        loan = db.get(Loan, loan_id)
        request.app.state.workflows.check_access(loan, user)
        return ok(view(loan))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=positive_int("PORT", 3003, 65535), access_log=False)
