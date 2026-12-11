#!/usr/bin/env bash
# Run everything WITHOUT Docker/Consul/RabbitMQ (services are pinned via *_URL variables, messaging is off).
# Needs: python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
set -euo pipefail
cd "$(dirname "$0")/.."
export DISCOVERY_ENABLED=false MESSAGING_ENABLED=false DATA_DIR="${DATA_DIR:-.data}"
export USER_SERVICE_URL=http://localhost:8080 PRODUCT_SERVICE_URL=http://localhost:8081
export ORDER_SERVICE_URL=http://localhost:8082 REVIEW_SERVICE_URL=http://localhost:8083
mkdir -p "$DATA_DIR"
pids=()
run() { PORT=$2 uvicorn "$1" --port "$2" --log-level warning & pids+=($!); }
trap 'kill "${pids[@]}" 2>/dev/null' EXIT INT TERM
run services.user_service.app:app 8080
run services.product_service.app:app 8081
run services.order_service.app:app 8082
run services.review_service.app:app 8083
run services.notification_service.app:app 8084
run gateway.app:app 8091
echo "Gateway on http://localhost:8091  (Swagger of each service: :8080/docs ... :8084/docs). Ctrl+C to stop."
wait
