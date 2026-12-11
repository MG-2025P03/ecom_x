"""Notification service: consumes events from RabbitMQ and 'sends' notifications (prints to the console).
It is a pure consumer - producers never wait for it, so it can be down or slow without affecting them."""
import json
import logging
import threading
from collections import Counter, deque
from datetime import datetime, timezone

import pika
from fastapi import FastAPI

from common.app_factory import create_app
from common.config import Settings
from common.messaging import ALL_QUEUES

log = logging.getLogger("notification-service")
settings = Settings("notification-service", 8084)

received = deque(maxlen=200)
counters: Counter = Counter()


def describe(event: str, d: dict) -> str:
    if event == "USER_REGISTERED":
        return f"User added: {d.get('id')}, {d.get('name')}"
    if event in ("PRODUCT_CREATED", "PRODUCT_UPDATED"):
        return f"Product {event.split('_')[1].lower()}: {d.get('name')}, {d.get('price')}"
    if event == "PRODUCT_DELETED":
        return f"Product deleted: {d.get('name')}"
    if event == "ORDER_PLACED":
        return f"Order #{d.get('order_id')} placed by user {d.get('user_id')}, total {d.get('total')}"
    if event == "ORDER_STATUS_CHANGED":
        return f"Order #{d.get('order_id')}: {d.get('from')} -> {d.get('to')}"
    if event == "REVIEW_SAVED":
        return f"Review for product {d.get('product_id')}: {d.get('rating')}/5 by {d.get('user')}"
    return f"{event}: {json.dumps(d)}"


def handle(queue: str, message: dict) -> None:
    text = describe(message.get("event", "UNKNOWN"), message.get("data", {}))
    print(f"[NOTIFICATION][{queue}] {text}  (from {message.get('service')}, request {message.get('request_id')})", flush=True)
    counters[queue] += 1
    received.appendleft({"queue": queue, "text": text, "message": message,
                         "received_at": datetime.now(timezone.utc).isoformat()})


class Consumer(threading.Thread):
    def __init__(self):
        super().__init__(name="rabbit-consumer", daemon=True)
        self._stop_event = threading.Event()

    def _on_message(self, channel, method, _props, body):
        try:
            handle(method.routing_key, json.loads(body))
            channel.basic_ack(method.delivery_tag)
        except Exception:  # noqa: BLE001 - poison message: drop instead of redelivering forever
            log.exception("bad message on %s", method.routing_key)
            channel.basic_nack(method.delivery_tag, requeue=False)

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                connection = pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))
                channel = connection.channel()
                channel.basic_qos(prefetch_count=10)
                for queue in ALL_QUEUES:
                    channel.queue_declare(queue=queue, durable=True)
                    channel.basic_consume(queue=queue, on_message_callback=self._on_message)
                log.info("consuming from %s", ", ".join(ALL_QUEUES))
                while not self._stop_event.is_set():
                    connection.process_data_events(time_limit=1)
                connection.close()
            except Exception as exc:  # noqa: BLE001 - broker down / connection lost: reconnect
                log.warning("RabbitMQ connection problem (%s); retrying in 5s", exc)
                self._stop_event.wait(5)

    def stop(self) -> None:
        self._stop_event.set()


consumer = Consumer()


def startup() -> None:
    if settings.messaging_enabled:
        consumer.start()


app: FastAPI = create_app(settings, "Notification Service", startup=startup, shutdown=consumer.stop)


@app.get("/notifications", tags=["notifications"])
def recent_notifications(limit: int = 50):
    return list(received)[: max(1, min(limit, 200))]


@app.get("/notifications/stats", tags=["notifications"])
def stats():
    return {"by_queue": dict(counters), "total": sum(counters.values())}
