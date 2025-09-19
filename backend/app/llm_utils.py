import os
import requests
import json

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")  # Ollama runs locally
MODEL = os.getenv("OLLAMA_MODEL", "mistral")

def ask_llm(prompt: str) -> dict:
    url = f"{OLLAMA_URL}/api/generate"
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False
    }
    resp = requests.post(url, json=payload)
    resp.raise_for_status()
    output = resp.json()["response"]
    try:
        return json.loads(output)
    except Exception:
        return {"error": "Could not parse LLM output", "raw": output}

def extract_with_llm(ocr_text: str) -> dict:
    prompt = f"""
You are a receipt parser. Extract structured fields from this OCR text.
OCR Text:
---
{ocr_text}
---

Respond ONLY in JSON with keys:
vendor, date, total, payment, items (list of {{name, price}}), categories (list).
If unknown, use null.
"""
    return ask_llm(prompt)
