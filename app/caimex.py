"""Talking to CAIMEX (OpenAI-compatible API).

Every call is logged as a "trace" so the judge view can show model, prompt,
time and tokens. Calls time out, retry once, then try the fallback model.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import base64
import json
import re
import ssl
import time

import httpx

from . import db
from .config import (CAIMEX_API_KEY, CAIMEX_BASE_URL, CAIMEX_CA_BUNDLE, CAIMEX_TIMEOUT,
                     MODEL_FALLBACK, MODELS, ai_enabled)


class CaimexError(Exception):
    pass


def _ssl_context():
    """Use the Windows/macOS certificate store when possible (it can fetch a missing
    intermediate certificate). Verification is never switched off."""
    if CAIMEX_CA_BUNDLE:
        return ssl.create_default_context(cafile=CAIMEX_CA_BUNDLE)
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return True


_client = None


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            base_url=CAIMEX_BASE_URL,
            headers={"Authorization": f"Bearer {CAIMEX_API_KEY}"},
            timeout=CAIMEX_TIMEOUT,
            verify=_ssl_context(),
            trust_env=False,
        )
    return _client


def trace(step, prompt, tier, model, ms, tokens, ok, detail=""):
    db.run("INSERT INTO traces(at,step,prompt,tier,model,ms,tokens,ok,detail) VALUES(?,?,?,?,?,?,?,?,?)",
           (db.now(), step, prompt, tier, model, int(ms), int(tokens or 0), 1 if ok else 0, str(detail)[:300]))


# The judge view's "AI outage drill" turns CAIMEX off for one request to show the app still works.
_outage = ContextVar("caimex_outage", default=False)


@contextmanager
def simulated_outage():
    token = _outage.set(True)
    try:
        yield
    finally:
        _outage.reset(token)


def _post(path: str, payload: dict) -> dict:
    if _outage.get():
        raise CaimexError("simulated outage (drill): CAIMEX unreachable")
    last = None
    for attempt in range(2):                      # try, then retry once
        try:
            r = client().post(path, json=payload)
            if r.status_code >= 400:
                raise CaimexError(f"HTTP {r.status_code}: {r.text[:200]}")
            return r.json()
        except (httpx.HTTPError, CaimexError) as e:
            last = e
            time.sleep(0.6 * (attempt + 1))
    raise CaimexError(str(last))


def _models_for(tier: str) -> list:
    models = [MODELS.get(tier) or MODELS["fast"]]
    if MODEL_FALLBACK and MODEL_FALLBACK not in models:
        models.append(MODEL_FALLBACK)
    return models


def parse_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply. Handles <think> blocks, code fences
    and extra words before or after the JSON."""
    text = text or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    if "</think>" in text:                                   # reply that starts mid-thought
        text = text.split("</think>")[-1]
    text = re.sub(r"```(?:json)?", "", text, flags=re.I).strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(text[i:])
                if isinstance(obj, dict):
                    return obj
            except Exception:
                continue
    raise ValueError("no complete JSON object in reply: " + text[:160].replace("\n", " "))


def chat_json(step: str, prompt_id: str, tier: str, system: str, user, max_tokens: int = 700) -> dict:
    """Send one prompt and return parsed JSON. `user` may be a string or a list of content parts."""
    if not ai_enabled():
        raise CaimexError("AI disabled (demo mode)")
    if not (MODELS.get(tier) or MODELS["fast"]):
        raise CaimexError(f"no model set for {tier}")
    max_tokens = max(max_tokens, 1500)       # room for models that think before answering
    errors = []
    for model in _models_for(tier):
        t0 = time.time()
        try:
            data = _post("/chat/completions", {
                "model": model,
                "temperature": 0,
                "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            })
            content = data["choices"][0]["message"].get("content") or ""
            tokens = (data.get("usage") or {}).get("total_tokens", 0)
            try:
                result = parse_json(content)
            except Exception:
                # one repair attempt
                data2 = _post("/chat/completions", {
                    "model": model, "temperature": 0, "max_tokens": max_tokens,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user},
                                 {"role": "assistant", "content": content},
                                 {"role": "user", "content": "Return ONLY the valid JSON object, nothing else."}],
                })
                content = data2["choices"][0]["message"].get("content") or ""
                tokens += (data2.get("usage") or {}).get("total_tokens", 0)
                result = parse_json(content)
            trace(step, prompt_id, tier, model, (time.time() - t0) * 1000, tokens, True, json.dumps(result)[:300])
            return result
        except Exception as e:
            trace(step, prompt_id, tier, model, (time.time() - t0) * 1000, 0, False, str(e))
            errors.append(f"{model}: {e}")
    raise CaimexError("; ".join(errors))


def chat_text(step: str, prompt_id: str, tier: str, system: str, user: str, max_tokens: int = 400) -> str:
    if not ai_enabled():
        raise CaimexError("AI disabled (demo mode)")
    model = MODELS.get(tier) or MODELS["fast"]
    t0 = time.time()
    try:
        data = _post("/chat/completions", {
            "model": model, "temperature": 0.2, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        text = data["choices"][0]["message"].get("content") or ""
        trace(step, prompt_id, tier, model, (time.time() - t0) * 1000,
              (data.get("usage") or {}).get("total_tokens", 0), True, text[:300])
        return text
    except Exception as e:
        trace(step, prompt_id, tier, model, (time.time() - t0) * 1000, 0, False, str(e))
        raise


def transcribe(wav_bytes: bytes, system: str) -> dict:
    """C1: voice note -> text. Tries a speech-to-text endpoint if MODEL_ASR is set,
    otherwise sends the audio to the omni model."""
    if not ai_enabled():
        raise CaimexError("AI disabled (demo mode)")
    if MODELS.get("asr"):
        t0 = time.time()
        try:
            r = client().post("/audio/transcriptions", data={"model": MODELS["asr"]},
                              files={"file": ("note.wav", wav_bytes, "audio/wav")})
            r.raise_for_status()
            text = r.json().get("text", "")
            trace("C1 Hear", "P1", "asr", MODELS["asr"], (time.time() - t0) * 1000, 0, True, text[:200])
            return {"text": text, "language": "mixed", "confidence": 0.8}
        except Exception as e:
            trace("C1 Hear", "P1", "asr", MODELS["asr"], (time.time() - t0) * 1000, 0, False, str(e))
    if not MODELS.get("omni"):
        raise CaimexError("NO_AUDIO_MODEL")
    b64 = base64.b64encode(wav_bytes).decode()
    content = [
        {"type": "input_audio", "input_audio": {"data": b64, "format": "wav"}},
        {"type": "text", "text": "Transcribe this voice note and return the JSON."},
    ]
    return chat_json("C1 Hear", "P1", "omni", system, content, max_tokens=400)


def see(image_bytes: bytes, mime: str, system: str, step: str = "C2 See", prompt_id: str = "P2") -> dict:
    """C2: image -> structured JSON (P2 general reading, P9 proof of payment)."""
    if not MODELS.get("vision"):
        raise CaimexError("NO_VISION_MODEL")
    b64 = base64.b64encode(image_bytes).decode()
    content = [
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        {"type": "text", "text": "Read this image and return the JSON."},
    ]
    return chat_json(step, prompt_id, "vision", system, content, max_tokens=900)


def embed(texts: list) -> list:
    if not ai_enabled():
        raise CaimexError("AI disabled (demo mode)")
    if not MODELS.get("embed"):
        raise CaimexError("NO_EMBED_MODEL")
    t0 = time.time()
    try:
        data = _post("/embeddings", {"model": MODELS["embed"], "input": texts})
        vecs = [d["embedding"] for d in data["data"]]
        trace("Embed", "-", "embed", MODELS["embed"], (time.time() - t0) * 1000,
              (data.get("usage") or {}).get("total_tokens", 0), True, f"{len(vecs)} vectors")
        return vecs
    except Exception as e:
        trace("Embed", "-", "embed", MODELS["embed"], (time.time() - t0) * 1000, 0, False, str(e))
        raise


def list_models() -> list:
    r = client().get("/models")
    r.raise_for_status()
    return [m.get("id") for m in r.json().get("data", [])]
