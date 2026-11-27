import os
import json
import asyncio
import redis.asyncio as redis
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

class AlpacaExecutor:
    def __init__(self):
        api_key = os.getenv("ALPACA_API_KEY")
        secret_key = os.getenv("ALPACA_SECRET_KEY")
        self.client = TradingClient(api_key=api_key, secret_key=secret_key, paper=True)
        self.trade_percent = float(os.getenv("TRADE_PERCENTAGE", "0.10"))

    def get_position_qty(self, symbol):
        """Helper to find position even if symbol format differs (ETH/USD vs ETHUSD)"""
        try:
            # Try direct lookup first
            pos = self.client.get_open_position(symbol)
            return pos.qty
        except Exception:
            # Backup: Search all positions manually
            positions = self.client.get_all_positions()
            # Clean the search symbol (remove /)
            clean_search = symbol.replace("/", "")
            
            for p in positions:
                # Compare cleaned versions
                if p.symbol.replace("/", "") == clean_search:
                    return p.qty
            return None

    def place_order(self, symbol, action, price):
        try:
            # 1. Normalize Symbol for the Order Request
            # Alpaca Crypto orders usually prefer "ETH/USD" or "BTC/USD"
            # but sometimes "ETHUSD" is required depending on the asset class.
            # We will use the symbol as received but handle the qty lookup carefully.
            
            if action == "BUY":
                account = self.client.get_account()
                buying_power = float(account.buying_power)
                
                if buying_power <= 0:
                    print("[ERROR] Account balance is $0.")
                    return None

                cash_to_spend = buying_power * self.trade_percent
                qty = round(cash_to_spend / price, 4)
                print(f"[CALC] Buying {qty} {symbol}")

            else:
                # Use our robust helper to find the quantity
                qty = self.get_position_qty(symbol)
                
                if qty is None:
                    print(f"[SKIP] No open position found for {symbol} (checked variants).")
                    return None
                print(f"[CALC] Selling entire position of {qty} {symbol}")

            # 2. Submit Order
            order_request = MarketOrderRequest(
                symbol=symbol,
                qty=qty,
                side=OrderSide.BUY if action == "BUY" else OrderSide.SELL,
                time_in_force=TimeInForce.GTC
            )

            order = self.client.submit_order(order_data=order_request)
            print(f"[SUCCESS] {action} {qty} {symbol} executed.")
            return order

        except Exception as e:
            print(f"[TRADE ERROR] {e}")
            return None

async def run_executor():
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("trade_signals")
    
    executor = AlpacaExecutor()
    print("[*] Executor Active. Monitoring for signals...", flush=True)

    async for message in pubsub.listen():
        if message['type'] == 'message':
            sig = json.loads(message['data'])
            # Ensure we pass the symbol and price correctly
            executor.place_order(sig['symbol'], sig['action'], float(sig['price']))

if __name__ == "__main__":
    asyncio.run(run_executor())
