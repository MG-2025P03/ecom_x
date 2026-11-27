import os
import json
import asyncio
import requests
import redis.asyncio as redis

# Configuration
OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434/api/generate")
MODEL_NAME = os.getenv("LLM_MODEL", "llama3")

async def analyze_with_ollama(tick_data):
    prompt = f"""
    You are a professional crypto trader. Analyze this ETH/USD data:
    Price: {tick_data['bid']}
    Time: {tick_data['time']}
    
    Instruction: Respond ONLY with a JSON object: {{"action": "BUY"}}, {{"action": "SELL"}}, or {{"action": "HOLD"}}.
    Do not provide any explanation or extra text.
    """
    
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "format": "json"
    }

    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=15)
        result = response.json()
        return json.loads(result['response'])
    except Exception as e:
        print(f"[BRAIN ERROR] AI Analysis failed: {e}")
        return {"action": "HOLD"}

async def run_brain():
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("market_ticks")
    
    print(f"[*] Brain Active: Using {MODEL_NAME} via Ollama...", flush=True)

    tick_counter = 0
    async for message in pubsub.listen():
        if message['type'] == 'message':
            tick_data = json.loads(message['data'])
            tick_counter += 1
            
            # Throttle: Analyze every 10th tick to save CPU/Time
            if tick_counter % 10 == 0:
                print(f"[ANALYZING] Tick #{tick_counter} for {tick_data['symbol']}...")
                decision = await analyze_with_ollama(tick_data)
                
                if decision.get("action") in ["BUY", "SELL"]:
                    signal = {
                        "symbol": tick_data['symbol'],
                        "action": decision['action'],
                        "price": tick_data['bid']
                    }
                    await r.publish("trade_signals", json.dumps(signal))
                    print(f"[SIGNAL] AI decided to {decision['action']}!")
                else:
                    print("[HOLD] AI decided to wait.")

if __name__ == "__main__":
    asyncio.run(run_brain())
