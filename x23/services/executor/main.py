import os
import json
import asyncio
import redis.asyncio as redis
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

async def run_executor():
    # 1. Setup Alpaca
    client = TradingClient(
        api_key=os.getenv("ALPACA_API_KEY"),
        secret_key=os.getenv("ALPACA_SECRET_KEY"),
        paper=True
    )

    # 2. Setup Redis
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("trade_signals")
    
    print("[*] Executor: Waiting for AI signals...", flush=True)

    async for message in pubsub.listen():
        if message['type'] == 'message':
            signal = json.loads(message['data'])
            
            side = OrderSide.BUY if signal['action'] == "BUY" else OrderSide.SELL
            
            # For ETH, we trade a small fractional amount
            order_request = MarketOrderRequest(
                symbol=signal['symbol'],
                qty=0.01, 
                side=side,
                time_in_force=TimeInForce.GTC
            )

            try:
                order = client.submit_order(order_data=order_request)
                print(f"[TRADE] Successfully placed {signal['action']} order for {signal['symbol']}! ID: {order.id}")
            except Exception as e:
                print(f"[TRADE ERROR] Execution failed: {e}")

if __name__ == "__main__":
    asyncio.run(run_executor())
