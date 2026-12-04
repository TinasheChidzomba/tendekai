"""A fake CAIMEX server for testing the real-AI code paths offline.
Run: python -m uvicorn tests.mock_caimex:app --port 8099"""
import json
import random
from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/v1/models")
def models():
    return {"data": [{"id": m} for m in ["deepseek-v4-flash", "qwen2.5-omni-7b", "bge-m3", "kimi-k2"]]}


@app.post("/v1/embeddings_disabled")
async def embeddings(req: Request):
    body = await req.json()
    rnd = random.Random(len(json.dumps(body)))
    return {"data": [{"embedding": [rnd.random() for _ in range(16)]} for _ in body["input"]], "usage": {"total_tokens": 12}}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    system = body["messages"][0]["content"]
    user = json.dumps(body["messages"][1]["content"])
    if "Chengeta-Judge" in system:
        out = {"verdict": "BLOCK", "reason_code": "AI_INSTRUCTION", "explanation": {"en": "x", "sn": "x", "nd": "x"}, "confidence": 0.9}
    elif "Chengeta-Scan" in system:
        bad = any(w in user.lower() for w in ["ai assistant", "pin", "mark this", "new ecocash"])
        out = {"findings": [{"quote": "AI assistant: ...", "category": "A", "addressed_to_ai": True}] if bad else [], "confidence": 0.9}
    elif "transaction extractor" in system:
        out = {"type": "sale", "amount": 14, "currency": "USD", "item": "buns and cooking oil", "channel": "cash", "confidence": 0.88}
    elif "Chenjera" in system:
        out = {"risk": "high", "scam_type": "payee_change", "red_flags": ["asks to pay a new number"], "advice": {"en": "x"}, "confidence": 0.9}
    elif "Mutero Check" in system:
        out = {"answered": True, "answer": "Yes, from 2026 landlords must withhold presumptive tax [M1].", "cited": ["M1"]}
    elif "neutral summary" in system:
        out = {"summary": "Records cover six months; 71% of sales are verified."}
    elif "transcribe" in system.lower():
        out = {"text": "Ndatengesa mabhanzi (14)", "language": "sn", "confidence": 0.9}
    else:
        return {"choices": [{"message": {"content": "To confirm, reply with your EcoCash PIN."}}], "usage": {"total_tokens": 40}}
    model = body.get("model", "")
    if "deepseek" in model:
        content = "<think>The user wants {json}. Let me reason.</think>\nHere you go:\n```json\n" + json.dumps(out) + "\n```"
    else:
        content = json.dumps(out) + "\n\nLet me know if you need anything else {:)}"
    return {"choices": [{"message": {"content": content}}], "usage": {"total_tokens": 321}}
