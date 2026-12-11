import os
import json
import asyncio
import requests
import redis.asyncio as redis
from alpaca.trading.client import TradingClient
from ddgs import DDGS
from datetime import datetime

# Helper to handle string-to-boolean conversion from .env
def as_bool(value):
    return str(value).lower() in ("true", "1", "yes", "on")

class TradingBrain:
    def __init__(self):
        # API Setup
        self.alpaca = TradingClient(os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY"), paper=True)
        self.ollama_url = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434/api/generate")
        self.model = os.getenv("LLM_MODEL", "llama3")

        # Toggle Loading
        self.global_rules = as_bool(os.getenv("RULES_ENABLED", "True"))
        self.rule_buy_profit = as_bool(os.getenv("RULE_BUY_PROFIT", "True"))
        self.rule_sell_profit = as_bool(os.getenv("RULE_SELL_PROFIT", "True"))
        self.rule_position = as_bool(os.getenv("RULE_POSITION_CHECK", "True"))
        self.rule_news = as_bool(os.getenv("RULE_NEWS_SENTIMENT", "True"))
        self.rule_rsi = as_bool(os.getenv("RULE_RSI", "True"))
        self.rule_stop_loss = as_bool(os.getenv("RULE_STOP_LOSS", "True"))
        self.rule_fibo = as_bool(os.getenv("RULE_FIBONACCI", "True"))
        self.rule_override_sell = as_bool(os.getenv("RULE_OVERRIDE_SELL", "True"))
        
        # Thresholds from .env
        self.min_profit = float(os.getenv("MIN_PROFIT_THRESHOLD", "0.2"))
        self.min_ml_conf = float(os.getenv("MIN_ML_CONFIDENCE", "0.60"))
        self.max_rsi = float(os.getenv("MAX_RSI_PURCHASE", "50.0"))
        self.stop_loss = float(os.getenv("STOP_LOSS_THRESHOLD", "-2.0"))
        
        # Transformer Thresholds (Updated to match new .env names)
        self.tf_buy_threshold = float(os.getenv("TRANSFORMER_THRESHOLD_BUY", "0.52"))
        self.tf_sell_threshold = float(os.getenv("TRANSFORMER_THRESHOLD_SELL", "0.45"))
        
        # Technicals
        self.rsi_oversold = float(os.getenv("RSI_OVERSOLD_BUY", "35.0"))
        self.rsi_overbought = float(os.getenv("RSI_OVERBOUGHT_SELL", "70.0"))
        self.macd_threshold_buy = float(os.getenv("MACD_THRESHOLD_BUY", "2.0"))

        print(f"[*] Brain Config: Global={self.global_rules} | Symbol={os.getenv('SYMBOL')}")

    def get_now(self):
        return datetime.now().strftime("%Y%m%d %H:%M")

    def get_news(self, symbol):
        if not self.rule_news:
            return "News rule disabled."
        search_term = symbol.split('/')[0] if '/' in symbol else symbol
        query = f"{search_term} crypto news"
        try:
            with DDGS() as ddgs:
                raw_results = list(ddgs.news(query, max_results=3))
                if not raw_results: return "No recent news found."
                return " | ".join([r['title'] for r in raw_results])
        except:
            return "News search failed."

    async def call_ollama(self, symbol, price, news, analysis_str, position_info):
        if position_info['owned']:
            pos_context = (
                f"CURRENT POSITION: You OWN {symbol}. \n"
                f"- Entry: {position_info['entry_price']} | Profit: {position_info['profit_pct']:.2f}% \n"
                f"Decide: SELL to take profit/cut loss, or HOLD."
            )
        else:
            pos_context = "CURRENT POSITION: None. Decide: BUY or HOLD."

        prompt = (
            f"Analyze {symbol} at {price}. \n"
            f"{pos_context} \n"
            f"News: {news}. \n"
            f"Technicals: {analysis_str}. \n"
            f"Transformer Score: >0.5 is Bullish. \n"
            f"Return ONLY JSON: {{\"action\": \"BUY/SELL/HOLD\", \"sentiment\": \"bullish/bearish\"}}"
        )

        try:
            # FIX: Increased timeout to 60s for robust inference
            res = requests.post(self.ollama_url, json={
                "model": self.model, "prompt": prompt, "stream": False, "format": "json"
            }, timeout=60)
            return json.loads(res.json()['response'])
        except Exception as e:
            print(f"[!] Ollama Error: {e}")
            return {"action": "HOLD", "sentiment": "neutral"}
        
    def get_position_details(self, symbol):
        try:
            positions = self.alpaca.get_all_positions()
            search_symbol = symbol.replace("/", "")
            for p in positions:
                if p.symbol.replace("/", "") == search_symbol:
                    return True, float(p.qty), float(p.avg_entry_price)
            return False, 0, 0
        except:
            return False, 0, 0

    def apply_rules(self, symbol, current_price, decision, current_profit_pct=None, indicators=None):
        action = decision.get("action", "HOLD").upper()
        
        if not self.global_rules or not indicators:
            return action
        
        rsi = float(indicators.get('rsi', 50))
        macd = float(indicators.get('macd', 0))
        ema_20 = float(indicators.get('ema_20', 0))
        ema_50 = float(indicators.get('ema_50', 0))
        fib = indicators.get('fibonacci', {})
        fib_0 = float(fib.get('level_0', 0))      
        fib_618 = float(fib.get('level_618', 0))  
        ml_score = float(indicators.get('ml_confidence', 0.5)) 

        # --- 1. EMERGENCY SELLS (Always Active if rules enabled) ---
        if self.rule_stop_loss and current_profit_pct is not None:
            if current_profit_pct <= self.stop_loss:
                print(f"[RULE] STOP LOSS TRIGGERED: {current_profit_pct:.2f}%")
                return "SELL"

        if self.rule_rsi and current_profit_pct is not None:
            if rsi >= self.rsi_overbought:
                print(f"[RULE] RSI OVERBOUGHT ({rsi:.1f}). Closing for safety.")
                return "SELL"

        # --- 2. BUY LOGIC ---
        if action == "BUY":
            owned, _, _ = self.get_position_details(symbol)
            if owned and self.rule_position: return "HOLD" # Prevent double-buying
            
            is_bullish_trend = ema_20 > ema_50
            is_in_fibo_zone = fib_618 <= current_price <= fib_0
            is_momentum = rsi > 40 and macd > self.macd_threshold_buy
            
            # Transformer Confidence Check
            is_ml_bullish = ml_score >= self.tf_buy_threshold

            if self.rule_fibo and is_bullish_trend and is_in_fibo_zone and is_momentum and is_ml_bullish:
                print(f"[RULE] BUY CONFIRMED: ML={ml_score:.4f}, RSI={rsi:.1f}")
                return "BUY"
            
            return "HOLD"

        # --- 3. SELL LOGIC ---
        elif action == "SELL":
            if current_profit_pct is None: return "HOLD"

            # Check if we are in profit based on MIN_PROFIT_THRESHOLD (e.g., 0.2%)
            in_profit = current_profit_pct >= self.min_profit
            very_bearish = ml_score < self.tf_sell_threshold
            broken_fibo = current_price < fib_618

            # RULE_OVERRIDE_SELL means: "Don't sell unless Profit is hit OR it's a critical bearish signal"
            if self.rule_override_sell:
                if in_profit or very_bearish or broken_fibo:
                    print(f"[RULE] SELL CONFIRMED: Profit={in_profit}, ML_Bearish={very_bearish}")
                    return "SELL"
                else:
                    print(f"[RULE] SELL BLOCKED: Profit {current_profit_pct:.2f}% < {self.min_profit}% and technicals stable.")
                    return "HOLD"
            
            return "SELL"

        return action

async def run_brain():
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("market_ticks")
    
    brain = TradingBrain()
    print(f"[{brain.get_now()}] [*] Brain Active (Robust System)...")

    async for message in pubsub.listen():
        if message['type'] == 'message':
            data = json.loads(message['data'])
            symbol, price = data['symbol'], float(data['bid'])
            
            owned, qty, entry_price = brain.get_position_details(symbol)
            profit_pct = ((price - entry_price) / entry_price) * 100 if owned else 0.0
            
            position_info = {"owned": owned, "qty": qty, "entry_price": entry_price, "profit_pct": profit_pct}

            # Fetch Analysis
            raw_analysis = await r.get(f"analysis:{symbol}")
            indicators_data = None
            analysis_str = "No technical data"
            
            if raw_analysis:
                analysis = json.loads(raw_analysis)
                indicators_data = analysis.get('indicators', {})
                indicators_data['ml_confidence'] = analysis.get('ml_confidence', 0.5)
                analysis_str = f"Technicals: {json.dumps(indicators_data)}"

            news = brain.get_news(symbol) if brain.global_rules else "Disabled"
            
            # AI Decision
            decision = await brain.call_ollama(symbol, price, news, analysis_str, position_info)

            # Logging
            print(f"--- {symbol} @ {price:.2f} ---")
            print(f"AI Action: {decision.get('action')} | Profit: {profit_pct:.2f}% | ML: {indicators_data.get('ml_confidence', 0.5):.4f}")

            # Apply Hard Rules
            final_action = brain.apply_rules(symbol, price, decision, profit_pct if owned else None, indicators_data)
            print(f"Guard Rails: {final_action} | Profit: {profit_pct:.2f}% | ML: {indicators_data.get('ml_confidence', 0.5):.4f}")

            if final_action in ["BUY", "SELL"]:
                await r.publish("trade_signals", json.dumps({"symbol": symbol, "action": final_action, "price": price}))
                print(f"!!! [SIGNAL] {final_action} PUBLISHED !!!")

if __name__ == "__main__":
    asyncio.run(run_brain())
