import os
import json
import asyncio
import requests
import redis.asyncio as redis

# Configuration
OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434/api/generate")
MODEL_NAME = os.getenv("LLM_MODEL", "llama3")

async def analyze_with_ollama(tick_data):
    print(f"[AI] Asking {MODEL_NAME} for advice on price {tick_data['bid']}...", flush=True)
    prompt = f"ETH/USD price is {tick_data['bid']}. Reply ONLY with JSON: {{\"action\": \"BUY\"}}, {{\"action\": \"SELL\"}}, or {{\"action\": \"HOLD\"}}"
    
    payload = {"model": MODEL_NAME, "prompt": prompt, "stream": False, "format": "json"}

    try:
        # Note: If Ollama is slow, this will hang the brain for a few seconds
        response = requests.post(OLLAMA_URL, json=payload, timeout=30)
        result = response.json()
        return json.loads(result['response'])
    except Exception as e:
        print(f"[AI ERROR] {e}", flush=True)
        return {"action": "HOLD"}

async def run_brain():
    # Connect to Redis
    r = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), decode_responses=True)
    pubsub = r.pubsub()
    
    # IMPORTANT: Ensure this matches the channel name in ingestor/main.py
    await pubsub.subscribe("market_ticks")
    
    print(f"[*] Brain Active: Listening for 'market_ticks'...", flush=True)

    async for message in pubsub.listen():
        if message['type'] == 'message':
            # HEARTBEAT: This proves the Brain is receiving data
            print(f"[RECEIVE] Data arrived from Redis: {message['data'][:50]}...", flush=True)
            
            tick_data = json.loads(message['data'])
            
            # Analyze EVERY tick for now to test
            decision = await analyze_with_ollama(tick_data)
            
            if decision.get("action") in ["BUY", "SELL"]:
                signal = {
                    "symbol": tick_data['symbol'],
                    "action": decision['action'],
                    "price": tick_data['bid']
                }
                await r.publish("trade_signals", json.dumps(signal))
                print(f"[SIGNAL SENT] {decision['action']}", flush=True)
            else:
                print(f"[DECISION] {decision.get('action', 'HOLD')}", flush=True)

if __name__ == "__main__":
    asyncio.run(run_brain())
