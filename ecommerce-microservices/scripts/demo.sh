#!/usr/bin/env bash
# End-to-end walk-through through the gateway. Requires: curl, jq.  Usage: ./scripts/demo.sh [gateway-url]
set -euo pipefail
GW="${1:-http://localhost:8091}"
j() { jq -r "$@"; }
step() { printf '\n\033[1;34m== %s\033[0m\n' "$*"; }

step "Register a customer and log in"
EMAIL="demo$RANDOM@example.com"
curl -s -X POST "$GW/user/api/users/register" -H 'Content-Type: application/json' \
  -d "{\"name\":\"Demo User\",\"email\":\"$EMAIL\",\"password\":\"password123\"}" | jq .
TOKEN=$(curl -s -X POST "$GW/user/api/users/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"password123\"}" | j .access_token)
AUTH="Authorization: Bearer $TOKEN"

step "Browse and search products (second call is served from the cache)"
curl -s "$GW/product/products" | j '.[0:3][] | "\(.id) \(.name) \(.price)"'
curl -s "$GW/product/products/search?q=mouse&max_price=50" | jq -c '.[] | {id,name,price}'

step "Add to cart and check out"
curl -s -X POST "$GW/order/cart/items" -H "$AUTH" -H 'Content-Type: application/json' -d '{"product_id":5,"quantity":2}' | jq -c .
ORDER=$(curl -s -X POST "$GW/order/orders" -H "$AUTH")
echo "$ORDER" | jq -c '{id,status,total}'
ORDER_ID=$(echo "$ORDER" | j .id)

step "Review the product, then see the aggregate rating on the product page"
curl -s -X POST "$GW/review/reviews" -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"product_id":5,"rating":5,"comment":"Great mouse"}' | jq -c .
curl -s "$GW/product/products/5" | jq -c '{name,stock,rating}'

step "Admin moves the order along (order tracking)"
ADMIN=$(curl -s -X POST "$GW/user/api/users/login" -H 'Content-Type: application/json' \
  -d '{"email":"admin@shop.example","password":"admin12345"}' | j .access_token)
curl -s -X PATCH "$GW/order/orders/$ORDER_ID/status" -H "Authorization: Bearer $ADMIN" \
  -H 'Content-Type: application/json' -d '{"status":"CONFIRMED"}' | jq -c '{status, history: [.history[].status]}'

step "Internal endpoints are blocked at the gateway"
curl -s -o /dev/null -w "HTTP %{http_code}\n" -X POST "$GW/product/internal/products/5/reserve" \
  -H 'Content-Type: application/json' -d '{"quantity":1}'

step "Gateway view of the discovered instances"
curl -s "$GW/routes" | jq -c .
echo; echo "Notifications were printed by the notification service:  docker compose logs notification-service"
