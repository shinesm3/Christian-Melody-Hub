"""One reliable way to get JSON text from an AI, shared by the daily series.

* Asks Google and Groq which models exist TODAY, so a retired model can never break a run again.
* Tries every usable Gemini model, then every usable Groq model.
* If everything is busy, waits and tries again (at most about 12 minutes of waiting per run).
"""
import json
import os
import re
import time

import requests

GEMINI = "https://generativelanguage.googleapis.com/v1beta"
GROQ = "https://api.groq.com/openai/v1"
GEMINI_FIRST = ["gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
GROQ_FIRST = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
MAX_WAIT = 12 * 60
_waited = 0
_models = {}


def _names(value):
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def _order(first, live):
    """Preferred models that exist, then other live ones. If the list could not be read, just try the preferred."""
    if not live:
        return list(dict.fromkeys(first))
    return list(dict.fromkeys([m for m in first if m in live] + live))


def gemini_models(key):
    if "gemini" not in _models:
        live = []
        try:
            r = requests.get(f"{GEMINI}/models", params={"key": key, "pageSize": 1000}, timeout=30)
            r.raise_for_status()
            for m in r.json().get("models", []):
                name = m["name"].split("/")[-1]
                if ("generateContent" in m.get("supportedGenerationMethods", []) and re.match(r"gemini-[\d.]+-flash", name)
                        and not re.search(r"image|tts|live|audio|exp|preview|embed|robot|computer", name)):
                    live.append(name)
        except Exception as exc:
            print("Gemini model list unavailable:", type(exc).__name__, flush=True)
        _models["gemini"] = _order(_names(os.getenv("GEMINI_MODELS")) + GEMINI_FIRST, sorted(live, reverse=True))[:5]
    return _models["gemini"]


def groq_models(key):
    if "groq" not in _models:
        live = []
        try:
            r = requests.get(f"{GROQ}/models", headers={"Authorization": "Bearer " + key}, timeout=30)
            r.raise_for_status()
            live = sorted(m["id"] for m in r.json().get("data", []) if m.get("active", True)
                          and not re.search(r"whisper|tts|guard|safeguard|orpheus|audio|vision|embed|compound", m["id"], re.I))
        except Exception as exc:
            print("Groq model list unavailable:", type(exc).__name__, flush=True)
        _models["groq"] = _order(GROQ_FIRST + _names(os.getenv("GROQ_MODEL")), live)[:5]
    return _models["groq"]


def _parse(text):
    text = re.sub(r"^\s*```(?:json)?|```\s*$", "", text.strip())
    data = json.loads(text)
    return data[0] if isinstance(data, list) and data else data


def _ask_gemini(model, key, prompt, temperature):
    r = requests.post(f"{GEMINI}/models/{model}:generateContent", params={"key": key}, timeout=120,
                      json={"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json", "temperature": temperature}})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return _parse(r.json()["candidates"][0]["content"]["parts"][0]["text"])


def _ask_groq(model, key, prompt):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"}, "max_completion_tokens": 8192}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    r = requests.post(f"{GROQ}/chat/completions", headers={"Authorization": "Bearer " + key}, json=body, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return _parse(r.json()["choices"][0]["message"]["content"])


def generate(prompt, temperature=0.8):
    """Return the AI's JSON object. Raises RuntimeError only after every model failed in every round."""
    global _waited
    gkey, qkey = os.getenv("GEMINI_API_KEY", "").strip(), os.getenv("GROQ_API_KEY", "").strip()
    if not gkey and not qkey:
        raise RuntimeError("Text generation failed: configure GEMINI_API_KEY or GROQ_API_KEY")
    for pause in (20, 60, 180, 300, None):
        calls = [("Gemini", m, lambda m=m: _ask_gemini(m, gkey, prompt, temperature)) for m in (gemini_models(gkey) if gkey else [])]
        calls += [("Groq", m, lambda m=m: _ask_groq(m, qkey, prompt)) for m in (groq_models(qkey) if qkey else [])]
        for provider, model, call in calls:
            try:
                data = call()
                print(f"AI text from {provider} {model}", flush=True)
                return data
            except Exception as exc:      # never print the exception text of a request: its URL holds the key
                why = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                print(f"{provider} {model}: {why}", flush=True)
        if pause is None or _waited + pause > MAX_WAIT:
            break
        print(f"All AI models are busy; waiting {pause} seconds.", flush=True)
        time.sleep(pause)
        _waited += pause
    raise RuntimeError("Every AI text model failed, also after waiting.")


def ref_key(text):
    """'സങ്കീർത്തനം 4:8' and 'Psalm 4:8' keep their book name; only digits used to survive, so books clashed."""
    return re.sub(r"[^a-z0-9\u0d00-\u0d7f]", "", str(text).lower().replace(":", "x"))
