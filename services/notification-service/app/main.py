import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import Event, Thread
from typing import Annotated

from bson import ObjectId
from fastapi import Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from pymongo import DESCENDING, IndexModel, MongoClient, ReturnDocument
from pymongo.errors import ConnectionFailure, ExecutionTimeout
from pymongo.write_concern import WriteConcern
from starlette.concurrency import run_in_threadpool

from .api import ApiError, DEPENDENCIES, SERVICE, actor, create_api, get_public_key, ok, page, positive_int, required
from .events import Consumer

BASE = "/api/v1/notifications"
NotificationId = Annotated[str, Path(pattern=r"^[a-fA-F0-9]{24}$")]
Page = Annotated[int, Query(ge=1, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def utc_now():
    return datetime.now(timezone.utc)


def public_notification(document):
    output = {key: value for key, value in document.items() if key not in {"_id", "user_id"}}
    return {"id": str(document["_id"]), **output}


@asynccontextmanager
async def lifespan(app):
    app.state.public_key = get_public_key()
    uri = required("MONGODB_URI")
    broker = required("RABBITMQ_URL")
    client = MongoClient(uri, tz_aware=True, maxPoolSize=5, serverSelectionTimeoutMS=2500, timeoutMS=3500)
    stop = Event()
    thread = None
    try:
        database = client.get_default_database()
        collection = database.get_collection("notifications", write_concern=WriteConcern(w=1, j=True))
        await run_in_threadpool(collection.create_indexes, [
            IndexModel("event_id", unique=True),
            IndexModel([("user_id", 1), ("created_at", DESCENDING), ("_id", DESCENDING)]),
            IndexModel([("user_id", 1), ("is_read", 1)]),
        ])
        consumer = Consumer(broker, collection)
        app.state.client = client
        app.state.collection = collection
        app.state.consumer = consumer
        thread = Thread(target=consumer.run, name="loan-event-consumer", args=(stop,), daemon=True)
        thread.start()
        yield
    finally:
        stop.set()
        if thread and thread.is_alive():
            await run_in_threadpool(thread.join, 12)
        client.close()


app = create_api(lifespan, (ConnectionFailure, ExecutionTimeout))


@app.get("/health/ready", tags=["Health"])
def ready(request: Request):
    checks = {"database": "up", "rabbitmq": "up" if request.app.state.consumer.ready else "down"}
    try:
        request.app.state.client.admin.command("ping")
    except (ConnectionFailure, ExecutionTimeout):
        checks["database"] = "down"
        DEPENDENCIES.labels("database").inc()
    healthy = all(state == "up" for state in checks.values())
    return JSONResponse({"status": "ready" if healthy else "not_ready", "service": SERVICE, "checks": checks},
                        200 if healthy else 503)


def owner(user):
    return {"user_id": str(user["id"])}


@app.get(BASE, tags=["Notifications"])
def list_notifications(request: Request, number: Annotated[int, Query(alias="page", ge=1, le=100000)] = 1,
                       limit: Limit = 20, unread: bool = False, user=Depends(actor)):
    collection = request.app.state.collection
    query = owner(user)
    if unread:
        query["is_read"] = False
    total = collection.count_documents(query)
    rows = collection.find(query).sort([("created_at", DESCENDING), ("_id", DESCENDING)]).skip((number - 1) * limit).limit(limit)
    return page([public_notification(row) for row in rows], total, number, limit)


@app.get(BASE + "/unread-count", tags=["Notifications"])
def unread_count(request: Request, user=Depends(actor)):
    count = request.app.state.collection.count_documents({**owner(user), "is_read": False})
    return ok({"count": count})


@app.patch(BASE + "/read-all", tags=["Notifications"])
def mark_all_read(request: Request, user=Depends(actor)):
    result = request.app.state.collection.update_many(
        {**owner(user), "is_read": False}, {"$set": {"is_read": True, "read_at": utc_now()}},
    )
    return ok({"updated": result.modified_count})


@app.patch(BASE + "/{notification_id}/read", tags=["Notifications"])
def mark_read(notification_id: NotificationId, request: Request, user=Depends(actor)):
    collection = request.app.state.collection
    query = {**owner(user), "_id": ObjectId(notification_id)}
    document = collection.find_one_and_update(
        {**query, "is_read": False}, {"$set": {"is_read": True, "read_at": utc_now()}},
        return_document=ReturnDocument.AFTER,
    )
    if document is None:
        document = collection.find_one(query)
    if document is None:
        raise ApiError(404, "NOTIFICATION_NOT_FOUND", "Notification not found.")
    return ok(public_notification(document))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=positive_int("PORT", 3004, 65535), access_log=False)
