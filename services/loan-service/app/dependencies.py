from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError

from .api import ApiError, DEPENDENCIES


class Member(BaseModel):
    id: UUID
    role: str
    is_active: bool


class Reservation(BaseModel):
    book_title: str
    available_copies: int


class Release(BaseModel):
    available_copies: int


class Clients:
    def __init__(self, user_url, book_url, token, timeout):
        self.user_url = user_url.rstrip("/")
        self.book_url = book_url.rstrip("/")
        self.http = httpx.Client(
            headers={"X-Internal-Token": token}, timeout=timeout,
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=3),
        )

    def request(self, method, url, correlation, model, dependency, payload=None, expected=None):
        try:
            response = self.http.request(method, url, json=payload, headers={"X-Correlation-ID": str(correlation)})
            body = response.json()
            if response.is_success and body.get("success") is True:
                return model.model_validate(body["data"])
            code = body.get("error", {}).get("code")
            if expected and expected.get(code) == response.status_code:
                raise ApiError(response.status_code, code, body["error"]["message"])
        except (httpx.RequestError, ValueError, KeyError, AttributeError, TypeError, ValidationError):
            pass
        DEPENDENCIES.labels(dependency).inc()
        raise ApiError(503, "DEPENDENCY_UNAVAILABLE", f"{dependency.title()} Service is temporarily unavailable.")

    def member(self, user_id, correlation):
        try:
            member = self.request("GET", f"{self.user_url}/internal/users/{user_id}/validate",
                                  correlation, Member, "user", expected={"USER_NOT_FOUND": 404})
        except ApiError as error:
            if error.code == "USER_NOT_FOUND":
                raise ApiError(403, "ACCOUNT_INACTIVE", "This account cannot borrow books.") from error
            raise
        if member.id != user_id or member.role != "MEMBER" or not member.is_active:
            raise ApiError(403, "ACCOUNT_INACTIVE", "This account cannot borrow books.")

    def reserve(self, loan):
        return self.request("POST", f"{self.book_url}/internal/books/{loan.book_id}/reserve",
                            loan.correlation_id, Reservation, "book", {"loan_id": str(loan.id)},
                            {"BOOK_NOT_FOUND": 404, "BOOK_UNAVAILABLE": 409})

    def release(self, loan):
        return self.request("POST", f"{self.book_url}/internal/books/{loan.book_id}/release",
                            loan.correlation_id, Release, "book", {"loan_id": str(loan.id)})

    def close(self):
        self.http.close()
