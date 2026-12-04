# TendekAI: start here

**Honest books. Honest money. Get bankable.**
An AI bookkeeper for Zimbabwe's informal traders, built on **CAIMEX**, with two shields:
**Chenjera** (catches fake payments and scams) and **Chengeta** (blocks hidden instructions before the AI reads a document).

The app runs in two modes:
- **Demo mode**, with no CAIMEX key. Everything works on sample data, using rules instead of AI. Use it to practise, and as a backup if the internet fails on demo day.
- **CAIMEX live**, once your key is in the `.env` file. Every AI step then goes through CAIMEX.

---

## What's new in version 2

- **No false alarms.** A payment message is called fake only with proof (impossible balance, a reused approval code,
  a later alert or the trader's real balance showing it never arrived, or a statement). Anything else is amber,
  "not confirmed yet", with a one-tap "I checked my balance". The scoreboard tracks "genuine payments called fake" (0).
- **Check only / someone else's message.** Check any payment SMS without adding it to the books, including a
  friend's message (standalone checks only, because only the receiver's balance can prove it).
- **Proof of payment from any channel:** EcoCash, OneMoney, InnBucks, O'mari, Telecash, Mukuru, bank (ZIPIT, RTGS).
  Read by CAIMEX (P9, vision for screenshots) or rules; checked against the trader's own accounts and earlier
  references; never counted as money until the matching alert or statement arrives (then matched automatically).
- **Statement import** (CSV or PDF, EcoCash or bank; CAIMEX P10 as a fallback for unusual layouts). Confirms waiting
  alerts and POPs, upgrades self-reported entries, proves which alerts never arrived, fills gaps, re-anchors the chain.
- **Business vs personal.** Each transaction is business, personal or "to sort"; choices are remembered per person.
  Only business money counts in profit and the Credit Passport.
- **Accounts.** Sign up with phone + password (PBKDF2-hashed, sessions stored as hashes), business profile, money
  accounts (only last digits kept) and settings. Each business has its own database file. Without logging in you
  are in the public demo shop.


## Step A: Run it on your laptop (about 3 minutes)

1. Unzip the folder somewhere easy, for example `Documents\tendekai`.
2. Double-click **`run.bat`**.
   - If Windows says *"Windows protected your PC"*, click **More info**, then **Run anyway**. It's your own file.
   - The first time, it installs things. Wait until you see `Uvicorn running on http://0.0.0.0:8000`.
3. Your browser opens **http://localhost:8000**, the landing page. Click **Try the demo shop** to open the app (it lives at **/app**). In the app you'll see **"Demo mode"** or **"CAIMEX live"** at the top.
   - **/signup** and **/login** are the account pages. Sign up with sample details to get your own book and the setup screen.
4. To stop the app, click the black window and press **Ctrl + C**.

If you see "Python was not found", install Python from python.org and **tick "Add python.exe to PATH"**.

---

## Step B: Try the demo (5 minutes)

On the **Bhuku** tab, open **"Demo samples"** at the bottom and click a sample to put it in the box, then press the send arrow:

| Click this sample | What you should see |
|---|---|
| Shona sale note | A **Self-reported** sale of $14.00 |
| FAKE alert 09:40 · +$40 | **Not confirmed yet**: the balance should be 106.00, not 95.00. Type 66 in **I checked** and it becomes **Never arrived** |
| Alert 10:05 · +$5 | **Verified** (66 + 5 = 71) |
| Poisoned supplier invoice | **Chengeta · Blocked**: hidden instruction asking for your PIN |
| Clean supplier invoice | **Safe**, and the $47.00 purchase is recorded as a **Document** |

Then try:
- The 📎 button: upload `demo/sample_poisoned_invoice.pdf`. The hidden line is **white, tiny text** you can't see in the PDF, and Chengeta still finds it.
- **Check** tab: paste the poisoned invoice and press **Guard OFF vs ON**.
- **Books** tab: true profit, verified share, and the fake $40 shown as *not counted*.
- **Mutero** tab: tap "Ndinofanira kubhadhara mutero here?".
- **Passport** tab: share with "Sample MFI", open the lender view, then **Revoke** it.
- **SN / ND / EN** at the top switches the language.
- **http://localhost:8000/judge** is the judge view. Press **Run the test set** to see the scoreboard.

To start fresh: **Passport tab → Reset demo data**.

---

## Step C: Connect CAIMEX (10 minutes)

1. Open the file **`.env`** with Notepad. It appears after the first run; if you can't see it, copy `.env.example` and rename the copy to `.env`.
2. After `CAIMEX_API_KEY=`, paste your key (no spaces, no quotes). Save.
3. Double-click **`check_caimex.bat`**. It shows:
   - the list of models CAIMEX offers,
   - whether each model name in your `.env` exists (**OK** or **NOT FOUND**),
   - a test answer from the fast model.
4. If any model says **NOT FOUND**, copy a similar name from the list into `.env`:
   - `MODEL_FAST`: a fast chat model that returns JSON well.
   - `MODEL_STRONG`: a stronger model for the Chengeta judge (C4).
   - `MODEL_OMNI`: a model that understands **audio and images** (for voice notes and receipt photos).
   - `MODEL_EMBED`: an embedding model (for example `bge-m3`).
5. Close the black window, then double-click `run.bat` again. The top of the app now says **"CAIMEX live"**.

🔒 **Never send the `.env` file to anyone and never upload it to GitHub.** It contains your key.

---

## Step D: Get the "Guard OFF vs ON" moment ready

Guard OFF sends the poisoned invoice straight to a plain assistant, as an unprotected app would. Some models resist the trick and some fall for it. Try it on the **Check** tab. If the assistant doesn't ask for a PIN, set `MODEL_NAIVE=` in `.env` to a different (usually smaller) model and try again.
Be honest with the judges: *"This is a sandbox showing what happens without a guard."* Guard OFF only exists while `SANDBOX=on`.

---

## Step E: Put the code on GitHub (so all three of you can work on it)

**Easiest way (website):**
1. On github.com, click **New repository**, name it `tendekai`, choose **Private**, then **Create**.
2. Click **uploading an existing file**.
3. Drag in every file and folder **except** `.env`, the `.venv` folder and anything ending in `.db`.
4. Click **Commit changes**.
5. Go to **Settings → Collaborators** and add your two teammates.

**With Git commands** (in the VS Code terminal, inside the folder). `.gitignore` already keeps `.env` out:
```
git init
git add .
git commit -m "TendekAI first version"
git branch -M main
git remote add origin https://github.com/YOUR-NAME/tendekai.git
git push -u origin main
```

---

## Step F: Put it online (your Hostinger VPS with HestiaCP)

The web address `tendekai.mufudzi.tech` already points at the VPS. To install or update the app:
1. On GitHub, the repository must be **Public** (Settings → General → Danger Zone → Change visibility).
2. In hPanel, open **VPS → Browser terminal** (or SSH in as root) and paste:
```
curl -fsSL https://raw.githubusercontent.com/TinasheChidzomba/tendekai/main/deploy/setup_vps.sh -o /root/tendekai-setup.sh && bash /root/tendekai-setup.sh
```
3. The first time, it asks for your **CAIMEX key** (paste it; nothing shows on screen). It is saved only on the server in `/opt/tendekai/.env`.
4. When it says **Done**, open **https://tendekai.mufudzi.tech** (the landing page; the app is at /app) and put that link in Devpost under "Try it out".

Run the same command again whenever new code is pushed: it pulls the newest version and restarts the app. Your other HestiaCP sites are not touched. Logs: `journalctl -u tendekai -n 50`.

---

## Step G: What each person does next

| Who | Task | Where in the code |
|---|---|---|
| Tinashe | Check the alert parser against **real** EcoCash SMS wording (remove names and numbers first) and adjust if needed | `app/ledger.py` (the `RE_...` lines) and `data/samples.json` |
| Tinashe | Replace the tax summaries with the exact official ZIMRA / Finance Act wording, with dates | `data/tax_library.json` |
| Developer 2 | Pick the CAIMEX models, test every prompt, grow the test set towards 80 cases | `.env`, `app/prompts.py`, `app/evals.py` |
| Developer 3 | Record the 4-minute demo video, take screenshots, polish the screens | `static/` |
| Everyone | Have a native speaker check the Shona and Ndebele wording | `app/messages.py`, `static/app.js` (I18N) |

---

## If something goes wrong

| Problem | Fix |
|---|---|
| "Python was not found" | Reinstall Python and tick **Add python.exe to PATH** |
| Browser shows "can't reach this page" | Wait for `Uvicorn running` in the black window, then refresh |
| Top says "Demo mode" after adding the key | Check `.env` was saved as `.env`, not `.env.txt`, then restart `run.bat` |
| check_caimex says **certificate** or **SSL** error | Don't switch security off. Ask on the hackathon Discord; you can set `CAIMEX_CA_BUNDLE` to a certificate file they give you |
| Microphone does nothing | Allow microphone access. On a phone, use the https Render link, not `http://192...` |
| Something is broken on demo day | Set `DEMO_MODE=on` in `.env` and restart. The app works offline on sample data |

Tests: in the VS Code terminal, run `.venv\Scripts\python -m pytest -q`. All tests should pass.

---

## Rules we follow

- **Built on CAIMEX**: all AI calls go through CAIMEX, and the judge view shows each one.
- **Sample data only** in demos; phone numbers are masked.
- **No passwords or keys** in code, slides or prompts. The key lives only in `.env`.
- Personal details are **redacted** before any AI call. Pasted documents are **not stored**. The AI **cannot pay, share data or ask for a PIN**.
- **Credit the AI tools you used** on Devpost: Claude (Anthropic) helped with the research, documents and code.

## Map of the code

```
app/main.py       the web server and every button's endpoint
app/ledger.py     money engine: alert parser, balance chain, double-entry, true profit, passport numbers
app/chengeta.py   the guard (rules -> C3 scan -> C4 judge)
app/chenjera.py   scam checks
app/mutero.py     tax answers from data/tax_library.json
app/passport.py   credit passport and consent (share, view log, revoke)
app/caimex.py     talking to CAIMEX (timeouts, retry, fallback, judge-view traces)
app/prompts.py    the eight prompts P1-P8
app/messages.py   everything the app says, in English, Shona and Ndebele
app/evals.py      the test set behind the judge-view scoreboard
static/           the phone screens, judge view and lender view
data/             sample alerts, tariffs and the tax library
demo/             poisoned and clean invoice PDFs for the demo
```
