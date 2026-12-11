# One parameterised image recipe for every Python service.
#   docker build -t shop/product-service --build-arg APP_MODULE=services.product_service.app:app --build-arg PORT=8081 .
FROM python:3.12-slim

ARG APP_MODULE
ARG PORT=8080
ENV APP_MODULE=${APP_MODULE} PORT=${PORT} PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY common ./common
COPY services ./services
COPY gateway ./gateway
COPY frontend ./frontend

RUN useradd --create-home app && mkdir -p /data/product-images && chown -R app /app /data
USER app
EXPOSE ${PORT}
CMD ["sh", "-c", "uvicorn ${APP_MODULE} --host 0.0.0.0 --port ${PORT}"]
