"""Mutero Check: tax questions answered ONLY from a small library of dated texts."""
import json
import math
import re

from . import caimex
from .config import ROOT, ai_enabled
from .messages import GUIDANCE, NOT_SURE
from .prompts import P7_MUTERO

LIB = json.loads((ROOT / "data" / "tax_library.json").read_text(encoding="utf-8"))["excerpts"]
_vectors = None

SHONA_HINTS = {"mutero": "tax", "rendi": "rent", "muridzi": "landlord", "imba": "landlord", "kubhadhara": "pay",
               "rezinesi": "licence", "layisense": "licence", "umthelo": "tax", "irenti": "rent"}


STOP = {"how", "much", "do", "does", "i", "the", "a", "an", "to", "is", "are", "what", "my", "me", "for", "of", "in",
        "on", "and", "or", "can", "need", "should", "here", "it", "be", "with", "if", "you", "your", "this", "that"}


def _tokens(text: str) -> set:
    words = set(re.findall(r"[a-z0-9%]+", text.lower())) - STOP
    return words | {SHONA_HINTS[w] for w in words if w in SHONA_HINTS}


def _keyword_rank(question: str):
    q = _tokens(question)
    scored = []
    for e in LIB:
        doc = _tokens(e["keywords"] + " " + e["title"])
        scored.append((len(q & doc), e))
    scored.sort(key=lambda x: -x[0])
    return scored


def _cos(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1
    nb = math.sqrt(sum(y * y for y in b)) or 1
    return dot / (na * nb)


def retrieve(question: str, k: int = 3):
    global _vectors
    from .config import MODELS
    if ai_enabled() and MODELS.get("embed"):
        try:
            if _vectors is None:
                _vectors = caimex.embed([e["title"] + ". " + e["text"] for e in LIB])
            qv = caimex.embed([question])[0]
            scored = sorted(((_cos(qv, v), e) for v, e in zip(_vectors, LIB)), key=lambda x: -x[0])
            return [e for s, e in scored[:k] if s > 0.3] or [e for s, e in _keyword_rank(question)[:k] if s > 0]
        except Exception:
            pass
    return [e for s, e in _keyword_rank(question)[:k] if s > 0]


def answer(question: str, lang: str = "en") -> dict:
    hits = retrieve(question)
    sources = [{"id": e["id"], "title": e["title"], "date": e["date"], "source": e["source"]} for e in hits]
    if not hits:
        return {"answered": False, "answer": NOT_SURE[lang], "sources": [], "guidance": GUIDANCE[lang]}
    if ai_enabled():
        try:
            block = "\n".join(f"[{e['id']}] {e['title']} ({e['date']}): {e['text']}" for e in hits)
            r = caimex.chat_json("C7 Mutero", "P7", "chat", P7_MUTERO,
                                 f"output_language: {lang}\nquestion: {question}\n<sources>\n{block}\n</sources>", max_tokens=500)
            if r.get("answered") and r.get("answer"):
                cited = [s for s in sources if s["id"] in (r.get("cited") or [])] or sources[:1]
                return {"answered": True, "answer": r["answer"], "sources": cited, "guidance": GUIDANCE[lang]}
            return {"answered": False, "answer": NOT_SURE[lang], "sources": [], "guidance": GUIDANCE[lang]}
        except Exception:
            pass
    top = hits[0]
    lead = {"en": "From the official texts", "sn": "Kubva mumagwaro epamutemo", "nd": "Kuvela emibhalweni esemthethweni"}[lang]
    return {"answered": True, "answer": f"{lead} [{top['id']}]: {top['text']}", "sources": sources[:1],
            "guidance": GUIDANCE[lang], "note": "Demo mode shows the matching excerpt. With CAIMEX it answers in your language."}
