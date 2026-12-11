"""Populate the approved Task #660727 fixture through the private PROD frontend."""

import argparse
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import socket
import stat
import subprocess
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo


TASK = "LF660727"
DAY = date(2026, 12, 10)
ZONE = ZoneInfo("Asia/Dhaka")
PROD_NODE = "ip-10-60-1-197"
LIBRARIAN = "lf660727.librarian@example.test"
MEMBERS = ("Asha Karim", "Rafi Hasan", "Maya Sen", "Nabil Chowdhury", "Tara Das")
BOOKS = (
    ("The Monsoon Map", "Anika Rahman", "Geography", 3),
    ("Rivers of the Bengal Delta", "Ishan Roy", "Geography", 2),
    ("A Field Guide to Urban Birds", "Mira Sayeed", "Nature", 4),
    ("The Lantern Library", "Leena Dutta", "Fiction", 3),
    ("Field Notes on the Night Sky", "Arun Bose", "Science", 2),
    ("The Last Tram to Shyambazar", "Nila Basu", "Historical Fiction", 3),
    ("Seasonal Kitchens of Bengal", "Samira Noor", "Cooking", 2),
    ("An Introduction to Reliable Software", "Dev Mehta", "Technology", 4),
    ("The Orchard Ledger", "Sana Chowdhury", "Mystery", 2),
    ("Small Gardens, Long Seasons", "Priya Alam", "Gardening", 3),
)


class FixtureError(Exception):
    pass


def member_email(number):
    return f"lf660727.reader{number:02d}@example.test"


def book_spec(number):
    title, author, category, copies = BOOKS[number - 1]
    base = f"9781960660{number:02d}"
    check = -sum(int(digit) * (1 if index % 2 == 0 else 3)
                 for index, digit in enumerate(base)) % 10
    return {"isbn": f"{base}{check}", "title": f"[{TASK}] {title}",
            "authors": [author], "category": category, "total_copies": copies}


def require_window():
    if datetime.now(ZONE).date() != DAY:
        raise FixtureError(f"The approved Asia/Dhaka fixture window is {DAY}.")


def private_seed():
    directory = Path.home() / ".libraflow-660727"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise FixtureError("Fixture state directory must be owned by this user with mode 0700.")
    path = directory / "credential-seed"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stored:
            info = os.fstat(stored.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise FixtureError("Fixture credential state must be a private owner-only file.")
            seed = stored.read(33)
        if len(seed) != 32:
            raise FixtureError("Fixture credential state is incomplete.")
    else:
        seed = secrets.token_bytes(32)
        with os.fdopen(fd, "wb") as stored:
            stored.write(seed)
    return seed


def password(seed, email):
    return hmac.new(seed, email.encode(), hashlib.sha256).hexdigest()


def api(service, path, *, method="GET", token=None, body=None, key=None, accepted=(200,)):
    if method != "GET":
        require_window()
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = key
    payload = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(body).encode()
    connection = http.client.HTTPConnection("127.0.0.1", 18080, timeout=25)
    try:
        connection.request(method, f"/{service}-api/api/v1{path}", payload, headers)
        response = connection.getresponse()
        result = json.loads(response.read())
        if response.status not in accepted or result.get("success") is not True:
            code = result.get("error", {}).get("code", "")
            code = code if re.fullmatch(r"[A-Z_]{1,50}", code) else "API_ERROR"
            raise FixtureError(f"{service} {method}: HTTP {response.status} {code}.")
        return result
    finally:
        connection.close()


def lookup(service, route, field, value, token):
    query = {"search": value, "limit": 100}
    if service == "books":
        query["include_inactive"] = "true"
    result = api(service, f"{route}?{urlencode(query)}", token=token)
    if result["pagination"]["total_pages"] > 1:
        raise FixtureError(f"{service} lookup exceeded one page.")
    return next((item for item in result["data"] if item[field] == value), None)


def login(email, secret, role):
    session = api("users", "/auth/login", method="POST",
                  body={"email": email, "password": secret})["data"]
    if session["user"]["role"] != role or session["user"]["email"] != email:
        raise FixtureError("Authenticated account did not match the fixture identity.")
    return session


def bootstrap(secret):
    require_window()
    command = [
        "sudo", "kubectl", "--kubeconfig", "/etc/rancher/k3s/k3s.yaml", "-n", "libraflow-prod",
        "exec", "-i", "deployment/libraflow-user-service", "--", "sh", "-c",
        'IFS= read -r LIBRARIAN_PASSWORD && export LIBRARIAN_PASSWORD && '
        'export LIBRARIAN_EMAIL="$1" LIBRARIAN_NAME="$2" && exec node src/bootstrap.js',
        "fixture-bootstrap", LIBRARIAN, f"[{TASK}] Fixture Librarian",
    ]
    completed = subprocess.run(command, input=secret + "\n", text=True, timeout=60,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if completed.returncode:
        raise FixtureError("The approved application librarian bootstrap did not succeed.")


def ensure_member(number, librarian_token, seed):
    email = member_email(number)
    name = f"{MEMBERS[number - 1]} [{TASK}]"
    secret = password(seed, email)
    existing = lookup("users", "/users", "email", email, librarian_token)
    if existing is None:
        session = api("users", "/auth/register", method="POST", accepted=(201,),
                      body={"full_name": name, "email": email, "password": secret})["data"]
    else:
        if existing["full_name"] != name or not existing["is_active"]:
            raise FixtureError(f"Member {number} does not match the approved active fixture.")
        session = login(email, secret, "MEMBER")
    if session["user"]["role"] != "MEMBER" or session["user"]["email"] != email:
        raise FixtureError(f"Member {number} registration did not match the fixture.")
    return session


def ensure_book(number, token):
    spec = book_spec(number)
    existing = lookup("books", "/books", "isbn", spec["isbn"], token)
    if existing is None:
        return api("books", "/books", method="POST", token=token, body=spec, accepted=(201,))["data"]
    if not existing["is_active"] or any(existing.get(key) != value for key, value in spec.items()):
        raise FixtureError(f"Book {number} conflicts with the approved fixture.")
    return existing


def wait_for_loan(loan, token, states):
    for _ in range(30):
        if loan["status"] in states:
            return loan
        if loan["status"] not in {"PENDING", "RETURN_PENDING"}:
            raise FixtureError(f"Unexpected fixture loan status {loan['status']}.")
        time.sleep(1)
        loan = api("loans", "/loans/" + loan["id"], token=token)["data"]
    raise FixtureError("The application did not settle a fixture loan within 30 seconds.")


def apply(bootstrap_librarian):
    if socket.gethostname().split(".", 1)[0] != PROD_NODE:
        raise FixtureError("Run this fixture on the approved PROD EC2 node.")
    require_window()
    api("books", "/books?limit=1")
    seed = private_seed()
    admin_secret = password(seed, LIBRARIAN)
    if bootstrap_librarian:
        bootstrap(admin_secret)
    admin = login(LIBRARIAN, admin_secret, "LIBRARIAN")["access_token"]
    members = [ensure_member(number, admin, seed) for number in range(1, 6)]
    books = [ensure_book(number, admin) for number in range(1, 11)]
    loans = []
    for index, book in enumerate(books):
        number = index + 1
        member = members[index // 2]
        token = member["access_token"]
        loan = api("loans", "/loans/borrow", method="POST", token=token,
                   key=f"lf660727-{DAY}-book{number:02d}", accepted=(200, 201, 202),
                   body={"book_id": book["id"]})["data"]
        loan = wait_for_loan(loan, token, {"ACTIVE", "RETURNED"})
        if (loan["user_id"] != member["user"]["id"] or loan["book_id"] != book["id"]
                or datetime.fromisoformat(loan["borrowed_at"]).astimezone(ZONE).date() != DAY):
            raise FixtureError(f"Loan {number} failed identity or borrow-window verification.")
        loans.append(loan)
    for index in (0, 2, 4, 6):
        loan = loans[index]
        token = members[index // 2]["access_token"]
        if loan["status"] != "RETURNED":
            loan = api("loans", f"/loans/{loan['id']}/return", method="POST",
                       token=token, accepted=(200, 202))["data"]
        loans[index] = wait_for_loan(loan, token, {"RETURNED"})
        if datetime.fromisoformat(loans[index]["returned_at"]).astimezone(ZONE).date() != DAY:
            raise FixtureError(f"Loan {index + 1} did not return in the approved window.")
    for index, (book, loan) in enumerate(zip(books, loans)):
        expected_status = "RETURNED" if index in (0, 2, 4, 6) else "ACTIVE"
        current = api("books", "/books/" + book["id"])["data"]
        if (loan["status"] != expected_status
                or current["available_copies"] != book["total_copies"] - (expected_status == "ACTIVE")):
            raise FixtureError(f"Unexpected final loan or inventory state for book {index + 1}.")
    print(json.dumps({"fixture": TASK, "date": str(DAY), "members": len(members), "books": len(books),
                      "borrows": len(loans), "returns": sum(loan["status"] == "RETURNED" for loan in loans),
                      "active": sum(loan["status"] == "ACTIVE" for loan in loans)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply the explicitly approved PROD fixture.")
    parser.add_argument("--bootstrap-librarian", action="store_true",
                        help="Use the separately approved first-librarian application bootstrap.")
    args = parser.parse_args()
    if args.bootstrap_librarian and not args.apply:
        parser.error("--bootstrap-librarian requires --apply.")
    if not args.apply:
        print(json.dumps({"fixture": TASK, "date": str(DAY),
                          "member_emails": [member_email(number) for number in range(1, 6)],
                          "books": [book_spec(number) for number in range(1, 11)],
                          "borrow": 10, "return": 4, "active": 6}, indent=2))
        return
    try:
        apply(args.bootstrap_librarian)
    except FixtureError as error:
        parser.exit(1, f"{error}\n")
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Fixture stopped ({type(error).__name__}). Reuse the same fixture on the approved date.\n")


if __name__ == "__main__":
    main()
