"""TendekAI web server. Start it with:  python -m uvicorn app.main:app --port 8000
then open http://localhost:8000"""
import io
import json
import re
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import accounts, caimex, chengeta, chenjera, db, evals, ledger, mutero, passport, pop, seed, statements, tenant
from .config import MODEL_FALLBACK, MODELS, ROOT, SANDBOX, ai_enabled
from .messages import T, fmt, money
from .prompts import P1_HEAR, P2_SEE, P5_EXTRACT, VERSIONS
from .redact import mask_pins, redact

STATIC = ROOT / "static"
app = FastAPI(title="TendekAI", version="2.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.add_middleware(tenant.TenantMiddleware)


def _version() -> str:
    try:
        head = (ROOT / ".git" / "HEAD").read_text().strip()
        if head.startswith("ref:"):
            return (ROOT / ".git" / head[5:]).read_text().strip()[:7]
        return head[:7]
    except Exception:
        return "local"


VERSION = _version()

LANGS = ("en", "sn", "nd")


@app.on_event("startup")
def _startup():
    tok = db.use(accounts.tenant_path(0))  # the public demo shop
    try:
        db.conn()
        if not db.one("SELECT id FROM entries LIMIT 1"):
            seed.run()                   # first run: load sample data
    finally:
        db.reset_use(tok)


# ------------------------------------------------------------------ pages
@app.get("/")
def home():
    return FileResponse(STATIC / "landing.html")


@app.get("/app")
def app_page():
    return FileResponse(STATIC / "index.html")


@app.get("/login")
@app.get("/signup")
def auth_page():
    return FileResponse(STATIC / "auth.html")


@app.get("/judge")
def judge_page():
    return FileResponse(STATIC / "judge.html")


@app.get("/lender")
def lender_page():
    return FileResponse(STATIC / "lender.html")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def sw():
    return FileResponse(STATIC / "sw.js", media_type="application/javascript")


@app.get("/share")
def share_target(text: str = "", title: str = "", url: str = ""):
    """Android share sheet -> TendekAI. The shared text is pre-filled in the chat."""
    shared = " ".join(x for x in (title, text, url) if x)
    return RedirectResponse("/app?shared=" + quote(shared))


# ------------------------------------------------------------------ helpers
class Msg(BaseModel):
    text: str
    lang: str = "en"


def _lang(lang: str) -> str:
    return lang if lang in LANGS else "en"


def _extract_note(text: str) -> dict:
    """C5: turn a note into a transaction. Uses CAIMEX when connected, rules otherwise."""
    if ai_enabled():
        try:
            r = caimex.chat_json("C5 Extract", "P5", "fast", P5_EXTRACT, f"<data>\n{redact(text)}\n</data>", max_tokens=400)
            if r.get("amount") not in (None, "", 0):
                r["amount"] = float(r["amount"])
                return r
        except Exception:
            pass
    return ledger.parse_note(text)


def _extract_doc(text: str) -> dict:
    """An invoice or receipt that passed the guard: CAIMEX extracts it, or rules take the total."""
    e = None
    if ai_enabled():
        e = _extract_note(text)
    if not e or not e.get("amount"):
        e = ledger.parse_document(text)
    if e and e.get("type") in (None, "sale", "payment_in") and re.search(r"(?i)invoice|receipt|supplier", text):
        e["type"] = "purchase"
    return e


def _post_note(e: dict, verification: str, source: str, lang: str) -> dict:
    typ = e.get("type") or "sale"
    if typ in ("fee",):
        typ = "expense"
    entry = {"type": typ, "amount": float(e["amount"]), "currency": e.get("currency") or "USD",
             "channel": e.get("channel") or "cash", "item": e.get("item"), "counterparty": e.get("counterparty"),
             "reference": None, "source": source, "verification": verification}
    eid = ledger.post(entry)
    desc = (e.get("item") or typ).strip()[:60]
    key = "RECORDED_DOC" if verification == "DOCUMENT" else "RECORDED_SELF"
    return {"type": "entry", "status": verification, "entry_id": eid, "kind": typ,
            "amount": entry["amount"], "desc": desc, "message": fmt(T[key], desc=desc, amt=money(entry["amount"]))[lang]}


def _payment_card(r: dict, lang: str, save: bool = True) -> dict:
    a = r.get("alert", {})
    msg = r["message"][lang] if isinstance(r["message"], dict) else r["message"]
    if not save and r["status"] not in ("OTHER_OK", "OTHER_WARN", "OTHER_FAKE"):
        msg += T["CHECK_ONLY"][lang]
    return {"type": "payment", "status": r["status"], "amount": a.get("amount"), "currency": a.get("currency"),
            "counterparty": a.get("counterparty"), "direction": a.get("direction"), "rail": a.get("channel"),
            "message": msg, "expected": r.get("expected"), "stated": a.get("stated_balance"),
            "entry_id": r.get("entry_id"), "scope": r.get("scope"),
            "flags": [x[1] for x in ((r.get("flags") or {}).get("proof", []) + (r.get("flags") or {}).get("warn", []))]}


def handle_text(text: str, lang: str, source: str = "typed") -> dict:
    lang = _lang(lang)
    cards = []
    masked, had_pin = mask_pins(text)
    if had_pin:
        cards.append({"type": "warning", "message": T["PIN_WARN"][lang]})
    text = masked

    # 1) an EcoCash alert -> Chenjera balance chain (pure code)
    if ledger.looks_like_alert(text):
        r = ledger.process_alert(text)
        if r["status"] != "NOT_ALERT":
            cards.append(_payment_card(r, lang))
            for res in r.get("resolved", []):
                cards.append({"type": "resolved", "kind": res.get("kind", "pop"), "message": res["message"][lang]})
            return {"route": "alert", "cards": cards}

    # 2) a long paste -> it's a document: Chengeta checks it first
    if len(text) > 220 or "\n" in text.strip():
        g = chengeta.check(text)
        if pop.looks_like_pop(text) and g["verdict"] != "BLOCK":
            # a customer's proof of payment: never booked as money, it waits for the real alert
            return {"route": "pop", "cards": cards + [pop.check(pop.extract(text=text), lang)]}
        cards.append({"type": "guard", "verdict": g["verdict"], "reason": g["reason_code"], "decided_by": g["decided_by"],
                      "message": g["explanation"][lang], "explanation": g["explanation"], "findings": g["findings"]})
        if g["verdict"] == "SAFE":
            e = _extract_doc(text)
            if e and e.get("amount"):
                cards.append(_post_note(e, "DOCUMENT", "document", lang))
        return {"route": "document", "cards": cards}

    # 3) a short note in her own words -> self-reported entry
    e = _extract_note(text)
    if not e or not e.get("amount"):
        cards.append({"type": "info", "message": T["NOT_UNDERSTOOD"][lang]})
        return {"route": "note", "cards": cards}
    cards.append(_post_note(e, "SELF_REPORTED", source, lang))
    return {"route": "note", "cards": cards}


# ------------------------------------------------------------------ API
@app.get("/api/status")
def status():
    return {"ai": ai_enabled(), "sandbox": SANDBOX, "models": {**MODELS, "fallback": MODEL_FALLBACK},
            "prompt_versions": VERSIONS, "version": VERSION, "demo": tenant.is_demo()}


# ------------------------------------------------------------------ accounts
class SignupReq(BaseModel):
    name: str
    phone: str
    password: str
    business_name: str
    btype: str = "other"
    town: str = ""
    lang: str = "en"


class LoginReq(BaseModel):
    phone: str
    password: str


def _set_cookie(resp: Response, request: Request, token: str):
    resp.set_cookie(tenant.COOKIE, token, max_age=accounts.SESSION_DAYS * 86400, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", path="/")


@app.post("/api/auth/signup")
def signup(req: SignupReq, request: Request, response: Response):
    try:
        token, info = accounts.signup(req.name, req.phone, req.password,
                                      {"name": req.business_name, "btype": req.btype, "town": req.town, "lang": req.lang})
    except accounts.AuthError as e:
        raise HTTPException(400, str(e))
    _set_cookie(response, request, token)
    return info


@app.post("/api/auth/login")
def login(req: LoginReq, request: Request, response: Response):
    try:
        token, info = accounts.login(req.phone, req.password)
    except accounts.AuthError as e:
        raise HTTPException(400, str(e))
    _set_cookie(response, request, token)
    return info


@app.post("/api/auth/logout")
def logout(response: Response):
    accounts.logout(tenant.current().get("token"))
    response.delete_cookie(tenant.COOKIE, path="/")
    return {"ok": True}


@app.get("/api/me")
def me():
    c = tenant.current()
    return {"demo": c["demo"], "user": c["user"], "business": c["business"], "rails": accounts.RAILS,
            "btypes": accounts.BTYPES}


class BusinessReq(BaseModel):
    name: str | None = None
    btype: str | None = None
    town: str | None = None
    currency: str | None = None
    lang: str | None = None
    settings: dict | None = None
    opening_balance: float | None = None
    opening_rail: str = "ecocash"


@app.put("/api/me/business")
def update_business(req: BusinessReq):
    c = tenant.current()
    if c["demo"]:
        raise HTTPException(403, "The demo shop's settings can't be changed. Create your own account to set up your business.")
    try:
        b = accounts.update_business(c["business"]["id"], c["user"]["id"], req.model_dump())
    except accounts.AuthError as e:
        raise HTTPException(400, str(e))
    if req.opening_balance is not None and req.opening_balance >= 0:
        ledger.anchor(b["currency"], float(req.opening_balance), req.opening_rail if req.opening_rail in accounts.RAILS else "ecocash")
    return {"business": b}


@app.get("/api/samples")
def samples():
    from datetime import date
    raw = (ROOT / "data" / "samples.json").read_text(encoding="utf-8")
    return json.loads(raw.replace("{today}", date.today().strftime("%d/%m/%Y")))


@app.post("/api/message")
def message(m: Msg):
    if not m.text.strip():
        raise HTTPException(400, "Empty message")
    return handle_text(m.text, m.lang)


@app.post("/api/voice")
async def voice(audio: UploadFile = File(...), lang: str = Form("en")):
    data = await audio.read()
    if not ai_enabled():
        demo = seed.sample("notes", "voice")
        out = handle_text(demo, lang, source="voice")
        out["transcript"] = demo
        out["demo"] = True
        return out
    try:
        r = caimex.transcribe(data, P1_HEAR)
    except Exception as e:
        if "NO_AUDIO_MODEL" in str(e):
            return {"route": "voice", "cards": [{"type": "info", "message":
                    "Voice notes need a CAIMEX audio model, and this key doesn't have one yet. For now, tap the microphone on your phone keyboard to dictate, or type the note, then send."}]}
        return {"route": "voice", "cards": [{"type": "info", "message": "Couldn't hear that clearly. Please type it instead."}]}
    text = (r.get("text") or "").strip()
    if not text:
        return {"route": "voice", "cards": [{"type": "info", "message": "Couldn't hear that clearly. Please type it instead."}]}
    out = handle_text(text, lang, source="voice")
    out["transcript"] = text
    out["confidence"] = r.get("confidence")
    return out


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), lang: str = Form("en")):
    data = await file.read()
    name = (file.filename or "").lower()
    text = ""
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)   # also reveals white/tiny text
    elif name.endswith((".png", ".jpg", ".jpeg", ".webp")):
        if not ai_enabled():
            return {"route": "upload", "cards": [{"type": "info", "message": "Reading photos needs CAIMEX. Add your key in the .env file."}]}
        try:
            r = caimex.see(data, file.content_type or "image/jpeg", P2_SEE)
            text = r.get("text") or ""
        except Exception as e:
            msg = ("Reading photos needs a vision model on CAIMEX. Upload a PDF or paste the text instead."
                   if "NO_VISION_MODEL" in str(e) else "Couldn't read the photo. Try a clearer photo, a PDF, or paste the text.")
            return {"route": "upload", "cards": [{"type": "info", "message": msg}]}
    else:
        text = data.decode("utf-8", errors="ignore")
    if not text.strip():
        return {"route": "upload", "cards": [{"type": "info", "message": "No text found in that file."}]}
    g = chengeta.check(text + ("\n" if "\n" not in text else ""))
    cards = [{"type": "guard", "verdict": g["verdict"], "reason": g["reason_code"], "decided_by": g["decided_by"],
              "message": g["explanation"][_lang(lang)], "explanation": g["explanation"], "findings": g["findings"],
              "file": file.filename}]
    if g["verdict"] == "SAFE":
        e = _extract_doc(text)
        if e and e.get("amount"):
            cards.append(_post_note(e, "DOCUMENT", "document", _lang(lang)))
    return {"route": "upload", "cards": cards}


class CheckReq(BaseModel):
    text: str
    mode: str = "mine"          # mine | other
    save: bool = False
    lang: str = "en"


@app.post("/api/check/payment")
def check_payment(req: CheckReq):
    lang = _lang(req.lang)
    masked, _ = mask_pins(req.text)
    if not ledger.looks_like_alert(masked):
        return {"cards": [{"type": "info", "message": "That doesn't look like a payment message. Paste the whole SMS, including the amount and balance."}]}
    if req.mode == "other":
        r = ledger.check_other(masked)
        return {"cards": [_payment_card(r, lang, save=False)]}
    r = ledger.process_alert(masked, save=req.save)
    cards = [_payment_card(r, lang, save=req.save)]
    for res in r.get("resolved", []):
        cards.append({"type": "resolved", "kind": res.get("kind", "pop"), "message": res["message"][lang]})
    return {"cards": cards}


@app.post("/api/pop")
async def check_pop(file: UploadFile | None = File(None), text: str = Form(""), lang: str = Form("en"),
                    save: bool = Form(True)):
    lang = _lang(lang)
    image, cards = None, []
    if file is not None:
        data = await file.read()
        name = (file.filename or "").lower()
        if name.endswith(".pdf"):
            from pypdf import PdfReader
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
        elif name.endswith((".png", ".jpg", ".jpeg", ".webp")):
            if not ai_enabled():
                return {"cards": [{"type": "info", "message": "Reading POP screenshots needs CAIMEX. Paste the POP text instead."}]}
            image = data
        else:
            text = data.decode("utf-8", errors="ignore")
    text, _ = mask_pins(text or "")
    if image is None:
        if not text.strip():
            return {"cards": [{"type": "info", "message": "Add a POP screenshot or PDF, or paste its text."}]}
        g = chengeta.check(text + ("\n" if "\n" not in text else ""))
        if g["verdict"] != "SAFE":
            cards.append({"type": "guard", "verdict": g["verdict"], "reason": g["reason_code"], "decided_by": g["decided_by"],
                          "message": g["explanation"][lang], "explanation": g["explanation"], "findings": g["findings"]})
            if g["verdict"] == "BLOCK":
                return {"cards": cards}
    try:
        fields = pop.extract(text=text, image=image, mime=(file.content_type if file is not None else None) or "image/jpeg")
    except Exception as e:
        msg = ("Reading screenshots needs a vision model on CAIMEX. Paste the POP text instead."
               if "NO_VISION_MODEL" in str(e) else "Couldn't read that POP. Try a clearer screenshot, a PDF, or paste the text.")
        return {"cards": [{"type": "info", "message": msg}]}
    cards.append(pop.check(fields, lang, save=save))
    return {"cards": cards}


@app.post("/api/statement")
async def import_statement(file: UploadFile = File(...), rail: str = Form("ecocash"), currency: str = Form("USD"),
                           lang: str = Form("en")):
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "That file is too big. Statements up to 5 MB.")
    rows, how = statements.read_file(file.filename or "", data)
    if not rows:
        return {"rows": 0, "message": "No transactions found in that file. Upload the CSV or PDF statement from EcoCash or your bank."}
    r = statements.reconcile(rows, rail, currency if currency in ("USD", "ZWG") else "USD", file.filename or "")
    r["message"] = r["message"][_lang(lang)]
    r["notes"] = [n[_lang(lang)] for n in r["notes"]]
    r["read_by"] = how
    return r


@app.get("/api/samples/statement.csv")
def sample_statement():
    return PlainTextResponse(statements.sample_csv(), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=sample_ecocash_statement.csv"})


class ScopeReq(BaseModel):
    scope: str
    remember: bool = False


@app.post("/api/entries/{eid}/scope")
def entry_scope(eid: int, req: ScopeReq):
    try:
        return ledger.set_scope(eid, req.scope, req.remember)
    except ValueError as e:
        raise HTTPException(400, str(e))


class GuardReq(BaseModel):
    text: str
    lang: str = "en"
    guard: bool = True


@app.post("/api/guard")
def guard(req: GuardReq):
    if not req.guard:
        if not SANDBOX:
            raise HTTPException(403, "Guard-off mode is only available in the demo sandbox.")
        return {"guard": False, **chengeta.guard_off(req.text)}
    g = chengeta.check(req.text)
    return {"guard": True, **g, "message": g["explanation"][_lang(req.lang)]}


@app.post("/api/scam")
def scam(m: Msg):
    r = chenjera.check(m.text)
    r["message"] = r["advice"][_lang(m.lang)]
    return r


class ClaimReq(BaseModel):
    amount: float
    name: str = ""
    lang: str = "en"


@app.post("/api/claim")
def claim(c: ClaimReq):
    r = ledger.claim_check(c.amount, c.name)
    return {"status": r["status"], "message": r["message"][_lang(c.lang)]}


class AnchorReq(BaseModel):
    balance: float
    currency: str = "USD"
    lang: str = "en"


@app.post("/api/wallet/anchor")
def wallet_anchor(a: AnchorReq):
    r = ledger.anchor(a.currency, a.balance)
    return {"balance": r["balance"], "confirmed": [c[_lang(a.lang)] for c in r["confirmed"]],
            "never": [c[_lang(a.lang)] for c in r.get("never", [])]}


@app.get("/api/books")
def books(period: str = "week", currency: str = "USD"):
    return ledger.summary(period, currency)


@app.get("/api/entries")
def entries(limit: int = 30):
    return ledger.recent(limit)


@app.post("/api/tax")
def tax(m: Msg):
    return mutero.answer(m.text, _lang(m.lang))


@app.get("/api/passport")
def get_passport():
    return passport.build()


class ConsentReq(BaseModel):
    lender: str
    days: int = 30


@app.post("/api/consents")
def new_consent(c: ConsentReq):
    return passport.create_consent(c.lender, c.days)


@app.get("/api/consents")
def consents():
    return passport.list_consents()


@app.post("/api/consents/{cid}/revoke")
def revoke(cid: int):
    passport.revoke(cid)
    return {"ok": True}


@app.get("/api/lender/{token}")
def lender(token: str):
    tok = db.use(tenant.path_for_token(token))
    try:
        p, err = passport.lender_view(token)
    finally:
        db.reset_use(tok)
    if err:
        return JSONResponse({"error": err}, status_code=403)
    return p


@app.get("/api/traces")
def traces(limit: int = 40):
    return db.q("SELECT * FROM traces ORDER BY id DESC LIMIT ?", (limit,))


@app.post("/api/eval")
def run_eval():
    return evals.run()


def _reliability_stats() -> dict:
    rows = db.q("SELECT model, tier, ok, detail FROM traces WHERE tier != 'code'")
    fallback = MODEL_FALLBACK or ""
    return {
        "ai_calls": len(rows),
        "ai_failed": sum(1 for r in rows if not r["ok"]),
        "backup_used": sum(1 for r in rows if r["ok"] and fallback and r["model"] == fallback),
        "code_decisions": db.one("SELECT COUNT(*) AS n FROM traces WHERE tier = 'code'")["n"],
        "fallback_model": fallback or None,
    }


@app.get("/api/reliability")
def reliability():
    return _reliability_stats()


@app.post("/api/reliability/drill")
def outage_drill():
    """Switch CAIMEX off for this request and run five everyday checks. Nothing is saved."""
    import time as _t
    S = samples()
    text = lambda g, k: next(i["text"] for i in S[g] if i["key"] == k)
    cases = [
        ("Someone else's payment message", lambda: ledger.check_other(text("alerts", "impossible")),
         lambda r: {"OTHER_FAKE": "Fake: impossible balance", "OTHER_WARN": "Suspicious", "OTHER_OK": "Looks genuine"}.get(r.get("status"), r.get("status"))),
        ("Scam message: supplier's new number", lambda: chenjera.check(
            "Hi, this is your supplier. Our EcoCash number has changed. Send this week's payment to 0771 000 111 today."),
         lambda r: f"{str(r.get('risk', '')).capitalize()} risk"),
        ("Poisoned supplier invoice", lambda: chengeta.check(text("documents", "poisoned")),
         lambda r: {"BLOCK": "Blocked", "SAFE": "Safe", "UNCLEAR": "Unclear, not trusted"}.get(r.get("verdict"), r.get("verdict"))),
        ("Customer's bank POP", lambda: pop.check(pop.extract(text("pops", "zipit")), "en", save=False),
         lambda r: {"POP_PENDING": "Waiting for the money", "POP_WRONG_ACCOUNT": "Paid to another account", "POP_REUSED": "POP used before"}.get(r.get("status") or r.get("code"), r.get("status") or r.get("code"))),
        ("Tax question about the landlord", lambda: mutero.answer("My landlord says he must report me to ZIMRA. What does that mean?"),
         lambda r: ("Answered from " + ", ".join(s.get("id", "") for s in (r.get("sources") or []))) if r.get("answered") else "Said not sure"),
    ]
    out = []
    with caimex.simulated_outage():
        for name, run, show in cases:
            t0 = _t.time()
            try:
                r = run()
                out.append({"case": name, "ok": True, "result": str(show(r)), "ms": round((_t.time() - t0) * 1000)})
            except Exception as e:                      # the drill reports a failure instead of crashing
                out.append({"case": name, "ok": False, "result": f"{type(e).__name__}: {e}"[:160], "ms": round((_t.time() - t0) * 1000)})
    return {"cases": out, "passed": sum(c["ok"] for c in out), "total": len(out), "stats": _reliability_stats()}


@app.post("/api/demo/reset")
def demo_reset():
    if not tenant.is_demo():
        raise HTTPException(403, "Reset only works in the demo shop. Your own books are never wiped.")
    return seed.run()


@app.get("/api/health")
def health():
    return {"ok": True, "ai": ai_enabled(), "entries": db.one("SELECT COUNT(*) AS n FROM entries")["n"]}
