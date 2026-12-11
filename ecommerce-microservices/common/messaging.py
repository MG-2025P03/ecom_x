"""RabbitMQ publishing helpers. Publishing never breaks the HTTP request: it runs after the response
(FastAPI BackgroundTasks) and failures are only logged."""
import json
import logging
from datetime import datetime, timezone

import pika

from common.config import Settings
from common.logging_utils import request_id_var

log = logging.getLogger("messaging")

USER_QUEUE = "UserQueue"
PRODUCT_QUEUE = "ProductQueue"
ORDER_QUEUE = "OrderQueue"
REVIEW_QUEUE = "ReviewQueue"
ALL_QUEUES = [USER_QUEUE, PRODUCT_QUEUE, ORDER_QUEUE, REVIEW_QUEUE]


def build_event(service: str, event: str, data: dict) -> dict:
    return {
        "event": event,
        "service": service,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id_var.get(),
        "data": data,
    }


def publish(settings: Settings, queue: str, message: dict) -> bool:
    if not settings.messaging_enabled:
        return False
    try:
        params = pika.URLParameters(settings.rabbitmq_url)
        params.socket_timeout = 3
        params.blocked_connection_timeout = 3
        connection = pika.BlockingConnection(params)
        try:
            channel = connection.channel()
            channel.queue_declare(queue=queue, durable=True)
            channel.basic_publish(
                exchange="",
                routing_key=queue,
                body=json.dumps(message, default=str),
                properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
            )
        finally:
            connection.close()
        return True
    except Exception as exc:  # noqa: BLE001 - messaging must never break the business flow
        log.warning("could not publish %s to %s: %s", message.get("event"), queue, exc)
        return False


def emit(background, settings: Settings, queue: str, event: str, data: dict) -> None:
    """Build the event now (captures the request id) and send it after the response is returned."""
    background.add_task(publish, settings, queue, build_event(settings.service_name, event, data))
