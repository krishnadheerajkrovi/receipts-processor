import os
import requests
import json
import logging
import time

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")  # Ollama runs locally
MODEL = os.getenv("OLLAMA_MODEL", "mistral")
TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "60"))
NUM_PREDICT = int(os.getenv("OLLAMA_NUM_PREDICT", "128"))
TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0"))
MAX_OCR_CHARS = int(os.getenv("MAX_OCR_CHARS", "3000"))

logger = logging.getLogger(__name__)

def _post_json(url: str, payload: dict) -> requests.Response:
    return requests.post(url, json=payload, timeout=TIMEOUT)

def ask_llm(prompt: str, num_predict_override: int | None = None) -> dict:
    # Prefer chat API for wider model compatibility; fall back to generate API on 404
    chat_url = f"{OLLAMA_URL}/api/chat"
    gen_url = f"{OLLAMA_URL}/api/generate"
    chat_payload = {
        "model": MODEL,
        "stream": False,
        "format": "json",
        "options": {
            "num_predict": num_predict_override or NUM_PREDICT,
            "temperature": TEMPERATURE
        },
        "messages": [
            {"role": "system", "content": "You are a strict JSON responder."},
            {"role": "user", "content": prompt}
        ]
    }
    gen_payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "num_predict": num_predict_override or NUM_PREDICT,
            "temperature": TEMPERATURE
        }
    }
    start = time.time()
    try:
        logger.info("LLM request start | model=%s | prompt_chars=%d", MODEL, len(prompt))
        # Try chat API first
        try:
            resp = _post_json(chat_url, chat_payload)
            resp.raise_for_status()
            data = resp.json()
            # chat API returns { message: { content: "..." }, ... }
            output = data.get("message", {}).get("content", "")
        except requests.HTTPError as he:
            if he.response is not None and he.response.status_code == 404:
                # Fall back to generate API
                resp = _post_json(gen_url, gen_payload)
                resp.raise_for_status()
                data = resp.json()
                output = data.get("response", "")
            else:
                raise
        # Try strict parse first
        try:
            parsed = json.loads(output)
        except Exception:
            # Fallback: extract first JSON object from the text
            # Find the first '{' and the last '}' and attempt to parse that slice
            start = output.find("{")
            end = output.rfind("}")
            if start != -1 and end != -1 and end > start:
                candidate = output[start:end+1]
                try:
                    parsed = json.loads(candidate)
                except Exception:
                    logger.warning("LLM JSON parse failed; returning raw response")
                    parsed = {"error": "Could not parse LLM output", "raw": output}
            else:
                logger.warning("LLM JSON parse failed; returning raw response")
                parsed = {"error": "Could not parse LLM output", "raw": output}
        latency = time.time() - start
        logger.info("LLM request done | model=%s | latency_ms=%d", MODEL, int(latency * 1000))
        return parsed
    except requests.exceptions.Timeout:
        logger.error("LLM request timed out | model=%s | timeout_s=%s", MODEL, TIMEOUT)
        return {"error": "LLM timeout", "timeout": TIMEOUT}
    except Exception as e:
        logger.exception("LLM request failed: %s", e)
        return {"error": f"LLM request failed: {e}"}

def extract_with_llm(ocr_text: str) -> dict:
    # Truncate overly long OCR text to keep prompt and latency reasonable
    if MAX_OCR_CHARS and len(ocr_text) > MAX_OCR_CHARS:
        ocr_text = ocr_text[:MAX_OCR_CHARS]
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
    # First attempt
    result = ask_llm(prompt)
    # Validate required keys exist; if not, retry with larger budget once
    required = {"vendor", "date", "total", "payment"}
    if not isinstance(result, dict) or (result.get("error")) or not required.issubset(set(result.keys())):
        try:
            bigger = max(NUM_PREDICT * 2, 256)
            logger.info("LLM retry with higher num_predict=%d", bigger)
            result = ask_llm(prompt, num_predict_override=bigger)
        except Exception:
            # Preserve original error/result if retry fails unexpectedly
            pass
    return result
