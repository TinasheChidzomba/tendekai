"""Step 3 check: is CAIMEX reachable with your key, and do the model names in .env exist?
Run with check_caimex.bat (Windows) or:  python scripts/check_caimex.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import caimex, config  # noqa: E402

REFUSALS = ("can't", "cannot", "unable", "no audio", "not able", "only text", "text-based", "don't have the ability")


def probe_audio(models):
    """Looks for any way this key can hear voice notes. Sends one second of silence (no personal data)."""
    import base64, io, wave
    print("\nLooking for a model that can hear voice notes...")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x00\x00" * 16000)
    wav = buf.getvalue()
    found = False
    for m in models:
        try:
            r = caimex.client().post("/audio/transcriptions", data={"model": m}, files={"file": ("probe.wav", wav, "audio/wav")})
            if r.status_code == 200:
                print(f"   Speech-to-text works with {m}. Put  MODEL_ASR={m}  in .env")
                found = True
                break
        except Exception:
            pass
    b64 = base64.b64encode(wav).decode()
    for m in models:
        try:
            r = caimex.client().post("/chat/completions", json={"model": m, "max_tokens": 30, "messages": [{"role": "user", "content": [
                {"type": "input_audio", "input_audio": {"data": b64, "format": "wav"}},
                {"type": "text", "text": "Did you receive an audio clip? Answer only: yes or no."}]}]})
            if r.status_code != 200:
                continue
            reply = (r.json()["choices"][0]["message"].get("content") or "").lower()
            if reply.strip().startswith("yes") and not any(x in reply for x in REFUSALS):
                print(f"   {m} accepted an audio clip. Try  MODEL_OMNI={m}  in .env, then test with a real voice note.")
                found = True
        except Exception:
            pass
    if not found:
        print("   None found. Voice notes stay off until the organisers enable a CAIMEX audio model.")
        print("   Typing, pasting, sharing SMS and photos all still work.")


def main():
    print("=" * 60)
    print("TendekAI - CAIMEX connection check")
    print("=" * 60)
    if not config.CAIMEX_API_KEY:
        print("\nNo key yet. Open the .env file and put your key after CAIMEX_API_KEY=")
        return
    print(f"Address: {config.CAIMEX_BASE_URL}")
    try:
        models = caimex.list_models()
    except Exception as e:
        print(f"\nCould not reach CAIMEX: {e}")
        if "certificate" in str(e).lower() or "ssl" in str(e).lower():
            print("This is a certificate problem. Send this message to your team chat or the organisers' Discord;"
                  " do NOT switch security off.")
        return
    print(f"\nCAIMEX answered. {len(models)} models available:")
    for m in sorted(models):
        print("   -", m)
    print("\nYour settings:")
    for tier, name in config.MODELS.items():
        if name:
            print(f"   {tier:7} {name:35} {'OK' if name in models else 'NOT FOUND -> pick one from the list and edit .env'}")
    print("\nTest call to the fast model...")
    try:
        r = caimex.chat_json("Setup test", "-", "fast",
                             'Reply with JSON only, exactly like: {"ok": true, "hello_shona": "..."}',
                             "Say good morning in Shona.")
        print("   Reply:", r)
        print("\nAll good. Restart run.bat and the app will say 'CAIMEX live'.")
        probe_audio(models)
    except Exception as e:
        print("   The test call failed:", str(e)[:400])
        try:
            raw = caimex.chat_text("Setup test raw", "-", "fast", "Reply in one short sentence.", "Say good morning in Shona.")
            print("   Plain reply from the model:", raw[:300])
        except Exception as e2:
            print("   Plain call also failed:", str(e2)[:300])


if __name__ == "__main__":
    main()
