import json
import logging
from datetime import timedelta
from time import monotonic

import pika
from prometheus_client import Gauge
from sqlalchemy import func, select

from .api import DEPENDENCIES, REGISTRY, log
from .database import OutboxEvent, now

EXCHANGE = "libraflow.events"
QUEUE = "notification.loan-events"
RETRY = QUEUE + ".retry"
DEAD = QUEUE + ".dlq"
PENDING = Gauge("libraflow_pending_outbox_events", "Events waiting for broker confirmation", registry=REGISTRY)


def declare(channel):
    channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
    channel.queue_declare(QUEUE, durable=True)
    channel.queue_declare(RETRY, durable=True)
    channel.queue_declare(DEAD, durable=True)
    for key in ("loan.created", "loan.returned", "loan.overdue"):
        channel.queue_bind(QUEUE, EXCHANGE, key)


class Publisher:
    def __init__(self, url, sessions):
        self.parameters = pika.URLParameters(url)
        self.parameters.connection_attempts = 1
        self.parameters.socket_timeout = 2
        self.parameters.stack_timeout = 4
        self.parameters.blocked_connection_timeout = 3
        self.parameters.heartbeat = 10
        self.sessions = sessions
        self.connection = None
        self.channel = None
        self.ready = False

    def connect(self):
        if self.connection and self.connection.is_open and self.channel and self.channel.is_open:
            self.connection.process_data_events(time_limit=0)
            return
        self.close()
        self.connection = pika.BlockingConnection(self.parameters)
        self.channel = self.connection.channel()
        declare(self.channel)
        self.channel.confirm_delivery()
        self.ready = True

    def close(self):
        self.ready = False
        if self.connection and self.connection.is_open:
            try:
                self.connection.close()
            except (pika.exceptions.AMQPError, OSError):
                pass
        self.connection = self.channel = None

    def publish(self, event):
        self.connect()
        payload = event.payload
        self.channel.basic_publish(
            EXCHANGE, event.event_type, json.dumps(payload).encode(),
            properties=pika.BasicProperties(
                delivery_mode=2, content_type="application/json", message_id=str(event.id),
                correlation_id=payload["correlation_id"], type=event.event_type,
            ),
            mandatory=True,
        )

    def flush(self, stop):
        with self.sessions() as db:
            PENDING.set(db.scalar(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.published_at.is_(None))))
        for _ in range(10):
            if stop.is_set():
                return
            failed = False
            with self.sessions.begin() as db:
                event = db.scalar(select(OutboxEvent).where(
                    OutboxEvent.published_at.is_(None), OutboxEvent.next_attempt_at <= now(),
                ).order_by(OutboxEvent.created_at).limit(1).with_for_update(skip_locked=True))
                if event is None:
                    return
                event.attempts += 1
                try:
                    self.publish(event)
                    event.published_at = now()
                    event.last_error = None
                except (pika.exceptions.AMQPError, OSError) as error:
                    failed = True
                    event.last_error = type(error).__name__
                    event.next_attempt_at = now() + timedelta(seconds=min(60, 2 ** min(event.attempts, 6)))
                    DEPENDENCIES.labels("rabbitmq").inc()
                    self.close()
                    log("outbox publish failed", logging.WARNING,
                        correlation_id=event.payload["correlation_id"], error_type=event.last_error)
            if failed:
                return

    def run(self, stop):
        try:
            while not stop.is_set():
                try:
                    self.flush(stop)
                    if stop.is_set():
                        break
                    self.connect()
                except Exception as error:
                    self.close()
                    if isinstance(error, (pika.exceptions.AMQPError, OSError)):
                        DEPENDENCIES.labels("rabbitmq").inc()
                    log("outbox worker will retry", logging.WARNING, error_type=type(error).__name__)
                stop.wait(2 if self.ready else 5)
        finally:
            self.close()


def reconcile(workflows, stop):
    next_scan = 0
    while not stop.is_set():
        try:
            workflows.reconcile()
            if monotonic() >= next_scan:
                workflows.overdue()
                next_scan = monotonic() + 60
        except Exception as error:
            log("loan reconciliation will retry", logging.WARNING, error_type=type(error).__name__)
        stop.wait(5)
