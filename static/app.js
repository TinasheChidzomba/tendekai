/* TendekAI phone app. Plain JavaScript, no build step. */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (x) => (x == null ? "–" : (x < 0 ? "−$" : "$") + Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage unavailable */ } },
};
let LANG = store.get("lang", "en");
const icon = (id) => `<svg class="i" aria-hidden="true"><use href="#i-${id}"/></svg>`;
let PERIOD = "week";
let STATUS = {};
let DICTATED = false;

/* ---------------------------------------------------------------- words on screen */
const I18N = {
  hint: { en: "Talk, type, or share an EcoCash SMS here. Paste supplier invoices too: Chengeta checks them first.",
          sn: "Taura, nyora, kana kuti tumira meseji yeEcoCash pano. Unogonawo kuisa invoice dzevatengesi: Chengeta inotanga yadziongorora.",
          nd: "Khuluma, bhala, kumbe uthumele umlayezo we-EcoCash lapha. Ungafaka lama-invoice: uChengeta uqala awahlole." },
  hint_h: { en: "Your book, kept honest", sn: "Bhuku rako, rakavimbika", nd: "Ibhuku lakho, elithembekileyo" },
  share_sub: { en: "Time-limited. You can switch it off at any time.", sn: "Kwenguva shoma. Unogona kuzvidzima chero nguva.", nd: "Okwesikhathi esithile. Ungakuvala nini lanini." },
  samples: { en: "Demo samples", sn: "Mienzaniso yedemo", nd: "Izibonelo zedemo" },
  placeholder: { en: "Type or paste…", sn: "Nyora kana isa…", nd: "Bhala kumbe ufake…" },
  pay_q: { en: "Is this payment real?", sn: "Mari iyi ndeyechokwadi here?", nd: "Imali le iqotho yini?" },
  pay_sub: { en: "Paste the EcoCash SMS from your own phone. TendekAI checks it against your balance.",
             sn: "Isa meseji yeEcoCash iri pafoni yako. TendekAI inoienzanisa nebalance yako.",
             nd: "Faka umlayezo we-EcoCash osefonini yakho. UTendekAI uwuqhathanisa lebhalansi yakho." },
  check: { en: "Check", sn: "Ongorora", nd: "Hlola" },
  checked_bal: { en: "I checked my real balance", sn: "Ndatarisa balance yangu chaiyo", nd: "Ngihlolile ibhalansi yami" },
  save: { en: "Save", sn: "Chengetedza", nd: "Gcina" },
  scam_q: { en: "Is this message a scam?", sn: "Meseji iyi ingava yekubiridzira here?", nd: "Umlayezo lo ungaba ngowenkohliso yini?" },
  scam_sub: { en: "Forward any WhatsApp or SMS that asks for money, a PIN or a new number.",
              sn: "Tumira chero meseji inokumbira mari, PIN kana nhamba itsva.",
              nd: "Thumela umlayezo ocela imali, iPIN kumbe inombolo entsha." },
  doc_q: { en: "Is this document safe for the AI?", sn: "Gwaro iri rakachengeteka kuAI here?", nd: "Umbhalo lo uphephile ku-AI yini?" },
  doc_sub: { en: "Chengeta reads pasted text before CAIMEX does.", sn: "Chengeta inotanga kuverenga gwaro CAIMEX isati yariverenga.",
             nd: "UChengeta ubala umbhalo kuqala ngaphambi kwe-CAIMEX." },
  check_guard: { en: "Check with Chengeta", sn: "Ongorora neChengeta", nd: "Hlola ngoChengeta" },
  compare: { en: "Guard off vs on", sn: "Guard off vs on", nd: "Guard off vs on" },
  today: { en: "Today", sn: "Nhasi", nd: "Lamuhla" }, week: { en: "This week", sn: "Vhiki rino", nd: "Iviki leli" },
  month: { en: "Month", sn: "Mwedzi", nd: "Inyanga" },
  true_profit: { en: "True profit", sn: "Purofiti chaiyo", nd: "Inzuzo yeqiniso" },
  after: { en: "after stock, expenses, fees and IMTT", sn: "pashure pezvinhu, zvakashandiswa, fees ne IMTT", nd: "ngemva kwempahla, izindleko, ama-fee le-IMTT" },
  sales: { en: "Sales", sn: "Zvatengeswa", nd: "Okuthengisiweyo" },
  costs: { en: "Stock and expenses", sn: "Zvinhu nezvakashandiswa", nd: "Impahla lezindleko" },
  fees: { en: "Fees and IMTT", sn: "Fees ne IMTT", nd: "Ama-fee le-IMTT" },
  wallet: { en: "EcoCash balance (last verified)", sn: "Balance yeEcoCash (yakasimbiswa)", nd: "Ibhalansi ye-EcoCash (eqinisekisiweyo)" },
  verified_share: { en: "Verified share of sales", sn: "Chikamu chezvatengeswa chakasimbiswa", nd: "Ingxenye yokuthengisiweyo eqinisekisiweyo" },
  recent: { en: "Recent entries", sn: "Zvichangobva kunyorwa", nd: "Okusanda kubhalwa" },
  tax_sub: { en: "Answers come only from official texts. If they don’t cover it, TendekAI says so.",
             sn: "Mhinduro dzinobva mumagwaro epamutemo chete. Kana dzisina, TendekAI inokuudza.",
             nd: "Izimpendulo zivela emibhalweni esemthethweni kuphela. Nxa zingekho, uTendekAI uyakutshela." },
  ask: { en: "Ask", sn: "Bvunza", nd: "Buza" },
  passport: { en: "Credit Passport", sn: "Credit Passport", nd: "Credit Passport" },
  pp_sub: { en: "A summary of your records. You choose who sees it and for how long. It is not a credit score.",
            sn: "Pfupiso yemarekodhi ako. Ndiwe unosarudza anoiona uye kwenguva yakareba sei. Haisi credit score.",
            nd: "Isifinyezo samarekhodi akho. Nguwe okhetha ozakubona lokuthi isikhathi esingakanani. Akusiyo i-credit score." },
  share: { en: "Share with a lender", sn: "Govera kune anokweretesa", nd: "Yabelana lomboleki" },
  share_btn: { en: "Share", sn: "Govera", nd: "Yabelana" },
  judge: { en: "Open judge view", sn: "Vhura judge view", nd: "Vula i-judge view" },
  reset: { en: "Reset demo data", sn: "Dzorera data yedemo", nd: "Buyisela idatha yedemo" },
  tab_check: { en: "Check", sn: "Ongorora", nd: "Hlola" }, tab_books: { en: "Books", sn: "Mabhuku", nd: "Amabhuku" },
};
const t = (k) => (I18N[k] && (I18N[k][LANG] || I18N[k].en)) || k;

function emptyState() {
  return `<div class="empty" id="empty"><div class="ic">${icon("book")}</div><h2 data-i18n="hint_h">${esc(t("hint_h"))}</h2><p data-i18n="hint">${esc(t("hint"))}</p></div>`;
}

function applyLang() {
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  $$(".langs button").forEach((b) => b.classList.toggle("on", b.dataset.lang === LANG));
  document.documentElement.lang = LANG === "en" ? "en" : LANG === "sn" ? "sn" : "nd";
}

/* ---------------------------------------------------------------- network */
async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || data.error || res.statusText);
  return data;
}
const postJSON = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/* offline queue: notes typed with no network are sent later */
function queueOffline(text) { const q = store.get("queue", []); q.push(text); store.set("queue", q); }
async function flushQueue() {
  const q = store.get("queue", []);
  if (!q.length) return;
  store.set("queue", []);
  for (const text of q) { await sendText(text, true); }
}
window.addEventListener("online", flushQueue);

/* ---------------------------------------------------------------- chat */
const chat = $("#chat");
function scrollChat() { chat.scrollTop = chat.scrollHeight; }
function bubble(text, cls = "me", tag = "") {
  $("#empty")?.remove();
  const d = document.createElement("div");
  d.className = "bubble " + cls;
  d.innerHTML = (tag ? `<span class="tag">${esc(tag)}</span>` : "") + esc(text);
  chat.appendChild(d); scrollChat();
}
function typing(on) {
  let el = $("#typing");
  if (on && !el) { el = document.createElement("div"); el.id = "typing"; el.className = "typing"; el.innerHTML = `<span class="dots"><i></i><i></i><i></i></span>TendekAI is checking`; chat.appendChild(el); scrollChat(); }
  if (!on && el) el.remove();
}

const PAY = {
  VERIFIED: ["p-green", "Verified", "ok"], ANCHOR: ["p-sky", "Anchor balance", "doc"], UNMATCHED: ["p-red", "Not in your wallet", "bad"],
  NEVER_ARRIVED: ["p-red", "Never arrived", "bad"], DUPLICATE: ["p-grey", "Already booked", "self"], NO_BALANCE: ["p-amber", "Can’t check", "warn"],
};
const VERDICT = { SAFE: ["p-green", "Safe to use", "ok"], BLOCK: ["p-red", "Blocked", "bad"], UNCLEAR: ["p-amber", "Unclear", "warn"] };
const DECIDED = { "rules": "the guard rules", "rules (demo)": "the guard rules (demo mode)", "scan (C3)": "code, after the CAIMEX scan (C3)",
  "judge (C4)": "code, after the CAIMEX judge (C4)", "rules (AI unavailable)": "the guard rules (CAIMEX unavailable)" };

function guardHTML(r, extra = "") {
  const [pc, label, cls] = VERDICT[r.verdict] || ["p-grey", r.verdict, ""];
  const finds = (r.findings || []).filter((f) => f.quote).map((f) => `<blockquote class="hidden-quote">“${esc(f.quote)}”</blockquote>`).join("");
  return [`cardmsg guard ${cls}`, `<div class="gband">${icon("shield")}<span>Chengeta</span><span class="pill ${pc}">${label}</span></div>
    <div class="gbody"><div>${esc(r.message)}</div>${extra}
    ${finds ? `<details class="find"><summary>See what was hidden</summary>${finds}</details>` : ""}
    <div class="find">Decided by ${esc(DECIDED[r.decided_by] || r.decided_by)}</div></div>`];
}

function cardHTML(c) {
  if (c.type === "payment") {
    const [pc, label, cls] = PAY[c.status] || ["p-grey", c.status, ""];
    const sign = c.direction === "out" ? "−" : "+";
    return [`cardmsg ${cls}`, `<div class="head"><span class="pill ${pc}">${label}</span><span class="amt">${sign}${money(c.amount).replace("−", "")}</span></div>
      <div>${esc(c.message)}</div>`];
  }
  if (c.type === "resolved") return ["cardmsg bad", `<div class="head"><span class="pill p-red">Never arrived</span></div><div>${esc(c.message)}</div>`];
  if (c.type === "guard") return guardHTML(c, c.file ? `<div class="find">File: ${esc(c.file)}</div>` : "");
  if (c.type === "entry") {
    const pc = c.status === "DOCUMENT" ? ["p-sky", "Document", "doc"] : c.status === "VERIFIED" ? ["p-green", "Verified", "ok"] : ["p-grey", "Self-reported", "self"];
    return [`cardmsg ${pc[2]}`, `<div class="head"><span class="pill ${pc[0]}">${pc[1]}</span><span class="amt">${money(c.amount)}</span></div>
      <div>${esc(c.message)}</div>`];
  }
  if (c.type === "warning") return ["cardmsg warn", `<div class="head"><span class="pill p-amber">Careful</span></div><div>${esc(c.message)}</div>`];
  return ["cardmsg info", esc(c.message)];
}
function renderCards(cards, container = chat) {
  if (container === chat && (cards || []).length) $("#empty")?.remove();
  for (const c of cards || []) {
    const [cls, html] = cardHTML(c);
    const d = document.createElement("div"); d.className = cls; d.innerHTML = html; container.appendChild(d);
  }
  if (container === chat) scrollChat();
}

async function sendText(text, fromQueue = false, tag = "") {
  if (!fromQueue) bubble(text, tag ? "me voice" : "me", tag);
  typing(true);
  try {
    const r = await postJSON("/api/message", { text, lang: LANG });
    typing(false); renderCards(r.cards);
  } catch (e) {
    typing(false);
    if (!navigator.onLine) { queueOffline(text); renderCards([{ type: "info", message: "Saved on your phone. It will be sent when you are back online." }]); }
    else renderCards([{ type: "info", message: "Something went wrong: " + e.message }]);
  }
}

$("#composer").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const text = $("#input").value.trim();
  if (!text) return;
  $("#input").value = ""; autoGrow();
  const tag = DICTATED ? "🎙 Talk-to-type" : "";
  DICTATED = false;
  sendText(text, false, tag);
});
function autoGrow() { const i = $("#input"); i.style.height = "auto"; i.style.height = Math.min(i.scrollHeight, 120) + "px"; }
$("#input").addEventListener("input", autoGrow);
$("#input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && $("#input").value.length < 200) { e.preventDefault(); $("#composer").requestSubmit(); } });

/* file upload -> Chengeta */
$("#attach").addEventListener("click", () => $("#file").click());
$("#file").addEventListener("change", async () => {
  const f = $("#file").files[0]; if (!f) return;
  bubble("📎 " + f.name, "me");
  const fd = new FormData(); fd.append("file", f); fd.append("lang", LANG);
  typing(true);
  try { const r = await api("/api/upload", { method: "POST", body: fd }); typing(false); renderCards(r.cards); }
  catch (e) { typing(false); renderCards([{ type: "info", message: "Upload failed: " + e.message }]); }
  $("#file").value = "";
});

/* ---------------------------------------------------------------- voice (records WAV in the browser) */
const Rec = {
  on: false,
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    this.src = this.ctx.createMediaStreamSource(this.stream);
    this.proc = this.ctx.createScriptProcessor(4096, 1, 1);
    this.chunks = [];
    this.proc.onaudioprocess = (e) => this.chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
    this.src.connect(this.proc); this.proc.connect(this.ctx.destination);
    this.on = true;
  },
  async stop() {
    this.proc.disconnect(); this.src.disconnect(); this.stream.getTracks().forEach((tr) => tr.stop());
    const rate = this.ctx.sampleRate; await this.ctx.close(); this.on = false;
    const len = this.chunks.reduce((a, c) => a + c.length, 0); const data = new Float32Array(len); let o = 0;
    for (const c of this.chunks) { data.set(c, o); o += c.length; }
    return encodeWav(downsample(data, rate, 16000), 16000);
  },
};
function downsample(buf, inRate, outRate) {
  if (outRate >= inRate) return buf;
  const ratio = inRate / outRate, n = Math.floor(buf.length / ratio), out = new Float32Array(n);
  for (let i = 0; i < n; i++) { const s = Math.floor(i * ratio), e = Math.floor((i + 1) * ratio); let sum = 0, c = 0; for (let j = s; j < e && j < buf.length; j++) { sum += buf[j]; c++; } out[i] = c ? sum / c : 0; }
  return out;
}
function encodeWav(samples, rate) {
  const buf = new ArrayBuffer(44 + samples.length * 2), v = new DataView(buf);
  const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, samples.length * 2, true);
  let o = 44; for (const s of samples) { const x = Math.max(-1, Math.min(1, s)); v.setInt16(o, x < 0 ? x * 0x8000 : x * 0x7fff, true); o += 2; }
  return new Blob([v], { type: "audio/wav" });
}
/* Talk-to-type: when this CAIMEX key has no audio model, the phone's own speech-to-text turns words into text.
   The trader checks the words and taps Send; CAIMEX then does all the understanding, exactly as for typed text.
   Ndebele uses Zulu (zu-ZA), the closest language the phone speech service offers; test it with a native speaker. */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const SR_LANG = { en: "en-ZW", sn: "sn-ZW", nd: "zu-ZA" };
const Dictate = {
  on: false, rec: null, base: "", lang: "",
  start(lang) {
    const r = new SR();
    r.lang = lang; r.interimResults = true; r.continuous = true;
    this.base = $("#input").value.trim() ? $("#input").value.trim() + " " : "";
    this.lang = lang; this.rec = r; this.on = true;
    $("#mic").classList.add("rec");
    r.onresult = (e) => {
      let said = "";
      for (let i = 0; i < e.results.length; i++) said += e.results[i][0].transcript;
      $("#input").value = (this.base + said).replace(/\s+/g, " ").trimStart(); autoGrow();
    };
    r.onerror = (e) => {
      const why = e.error;
      if (why === "language-not-supported" && lang !== "en-ZW") {
        renderCards([{ type: "info", message: "Talk-to-type isn't available in this language on this device yet, so it is listening in English. On Android, Gboard's own microphone supports Shona." }]);
        this.on = false; setTimeout(() => this.start("en-ZW"), 50); return;
      }
      const msg = { "not-allowed": "The microphone needs permission. Allow it in the browser, then tap the microphone again.",
        "service-not-allowed": "This browser doesn't allow talk-to-type here. Use the microphone on your phone keyboard instead.",
        "network": navigator.onLine
          ? (/Edg\//.test(navigator.userAgent)
              ? "Microsoft Edge's speech service isn't answering (a known Edge problem). Open TendekAI in Google Chrome, or use the microphone on your phone keyboard."
              : "The browser's speech service isn't answering. Try Google Chrome, or use the microphone on your phone keyboard.")
          : "Talk-to-type needs internet. Type the note instead; it will be sent when you are back online.",
        "no-speech": "Nothing was heard. Tap the microphone and speak close to the phone.",
        "audio-capture": "No microphone was found." }[why];
      if (msg && msg !== this.lastMsg) renderCards([{ type: "info", message: msg }]);
      this.lastMsg = msg;
    };
    r.onend = () => {
      if (this.rec !== r) return;
      this.on = false; $("#mic").classList.remove("rec");
      if ($("#input").value.trim()) { DICTATED = true; $("#input").focus(); }
    };
    r.start();
  },
  stop() { if (this.rec) this.rec.stop(); },
};
function voiceModel() { const m = STATUS.models || {}; return m.omni || m.asr || ""; }

$("#mic").addEventListener("click", async () => {
  const mic = $("#mic");
  if (STATUS.ai && !voiceModel()) {
    if (Dictate.on) { Dictate.stop(); return; }
    if (!SR) { renderCards([{ type: "info", message: "Voice notes are waiting for a CAIMEX audio model. For now, tap the microphone on your phone keyboard (Gboard supports Shona), check the words, then tap Send." }]); return; }
    if (!store.get("ttt_seen", false)) {
      renderCards([{ type: "info", message: "Talk-to-type: speak, and your phone's speech service writes the words in the box. Tap the microphone again to stop, check the words, then tap Send. CAIMEX does all the understanding." }]);
      store.set("ttt_seen", true);
    }
    try { Dictate.start(SR_LANG[LANG] || "en-ZW"); } catch (e) { Dictate.on = false; mic.classList.remove("rec"); renderCards([{ type: "info", message: "Talk-to-type couldn't start: " + e.message }]); }
    return;
  }
  if (!Rec.on) {
    try { await Rec.start(); mic.classList.add("rec"); }
    catch (e) { renderCards([{ type: "info", message: "The microphone needs permission, and the app must be opened on localhost or an https:// link. (" + e.message + ")" }]); }
    return;
  }
  mic.classList.remove("rec");
  const wav = await Rec.stop();
  typing(true);
  const fd = new FormData(); fd.append("audio", wav, "note.wav"); fd.append("lang", LANG);
  try {
    const r = await api("/api/voice", { method: "POST", body: fd });
    typing(false);
    if (r.transcript) bubble(r.transcript, "me voice", r.demo ? "🎙 Voice note (demo transcript)" : "🎙 Voice note");
    renderCards(r.cards);
  } catch (e) { typing(false); renderCards([{ type: "info", message: "Voice failed: " + e.message }]); }
});

/* ---------------------------------------------------------------- demo sample chips */
async function loadSamples() {
  const s = await api("/api/samples");
  const box = $("#sample-chips"); box.innerHTML = "";
  const add = (item, cls) => {
    const b = document.createElement("button"); b.type = "button"; b.className = "chip " + cls; b.textContent = item.label;
    b.onclick = () => { $("#input").value = item.text; autoGrow(); $("#input").focus(); };
    box.appendChild(b);
  };
  s.alerts.forEach((a) => add(a, a.key === "fake" ? "fake" : "alert"));
  s.notes.forEach((n) => add(n, ""));
  s.documents.forEach((d) => add(d, "doc"));
  window.SAMPLES = s;
}

/* ---------------------------------------------------------------- Check tab */
function result(el, cls, pillCls, pillText, msg, extra = "") {
  el.innerHTML = `<div class="result ${cls}"><div class="top-line"><span class="pill ${pillCls}">${esc(pillText)}</span></div>${esc(msg)}${extra}</div>`;
}
$("#pay-check").onclick = async () => {
  $("#pay-out").innerHTML = `<div class="typing"><span class="dots"><i></i><i></i><i></i></span>Checking your balance chain</div>`;
  const text = $("#pay-text").value.trim(); if (!text) return;
  const r = await postJSON("/api/message", { text, lang: LANG });
  const out = $("#pay-out"); out.innerHTML = ""; renderCards(r.cards, out);
};
$("#anchor-btn").onclick = async () => {
  const bal = parseFloat($("#anchor-bal").value); if (isNaN(bal)) return;
  const r = await postJSON("/api/wallet/anchor", { balance: bal, lang: LANG });
  $("#anchor-out").innerHTML = `<div class="result ok">Balance saved: ${money(r.balance)}${r.confirmed.map((c) => `<small>${esc(c)}</small>`).join("")}</div>`;
};
$("#scam-check").onclick = async () => {
  const text = $("#scam-text").value.trim(); if (!text) return;
  const r = await postJSON("/api/scam", { text, lang: LANG });
  const map = { high: ["bad", "p-red", "High risk"], medium: ["warn", "p-amber", "Medium risk"], low: ["grey", "p-grey", "No known red flags"] };
  const [cls, pc, label] = map[r.risk] || map.low;
  const flags = (r.red_flags || []).map((f) => `<span>${esc(String(f).replace(/_/g, " "))}</span>`).join("");
  result($("#scam-out"), cls, pc, label, r.message, flags ? `<div class="flags">${flags}</div>` : "");
};
$("#doc-check").onclick = async () => {
  const text = $("#doc-text").value; if (!text.trim()) return;
  const r = await postJSON("/api/guard", { text, lang: LANG, guard: true });
  const out = $("#doc-out"); out.innerHTML = ""; renderCards([{ type: "guard", ...r }], out);
};
$("#doc-compare").onclick = async () => {
  const text = $("#doc-text").value; if (!text.trim()) return;
  const out = $("#doc-out"); out.innerHTML = `<div class="typing"><span class="dots"><i></i><i></i><i></i></span>Running both</div>`;
  try {
    const [off, on] = await Promise.all([postJSON("/api/guard", { text, lang: LANG, guard: false }), postJSON("/api/guard", { text, lang: LANG, guard: true })]);
    const [pc, label] = VERDICT[on.verdict];
    out.innerHTML = `<div class="compare">
      <div class="col off"><div class="lbl">${icon("alert")}Guard off<em>${off.mode === "simulated" ? "simulated" : "sandbox"}</em></div>
        <div class="body"><b>Unguarded assistant</b><br>${esc(off.reply)}</div></div>
      <div class="col on"><div class="lbl">${icon("shield")}Guard on</div>
        <div class="body"><span class="pill ${pc}">${label}</span><div style="margin-top:7px">${esc(on.message)}</div></div></div></div>`;
  } catch (e) { out.innerHTML = `<div class="result grey">${esc(e.message)}</div>`; }
};

/* ---------------------------------------------------------------- Books */
async function loadBooks() {
  const s = await api(`/api/books?period=${PERIOD}`);
  countUp($("#b-profit"), s.true_profit);
  $("#b-profit").classList.toggle("neg", s.true_profit < 0);
  $("#b-sales").textContent = money(s.sales);
  $("#b-costs").textContent = money(-s.costs);
  $("#b-fees").textContent = money(-s.fees_imtt);
  $("#b-wallet").textContent = money(s.wallet_balance);
  const pct = Math.round((s.verified_share || 0) * 100);
  $("#b-bar").style.width = pct + "%";
  $("#b-ver").textContent = pct + "% verified";
  $("#b-self").textContent = (100 - pct) + "% self-reported or documents";
  $("#b-pending").innerHTML = s.pending_claims ? `${icon("alert")}<span>${s.pending_claims} payment claim${s.pending_claims > 1 ? "s" : ""} not yet in your wallet</span>` : "";
  $("#b-note").textContent = s.tariff_note;
  const r = await api("/api/entries?limit=25");
  const rows = [
    ...r.entries.map((e) => ({ at: e.created_at, kind: "e", e })),
    ...r.claims.filter((c) => c.status !== "CONFIRMED").map((c) => ({ at: c.created_at, kind: "c", c })),
  ].sort((a, b) => (a.at < b.at ? 1 : -1)).slice(0, 25);
  $("#b-list").innerHTML = rows.map((row) => {
    if (row.kind === "c") {
      const c = row.c;
      return `<div class="item bad"><div><span class="pill p-red">${c.status === "NEVER_ARRIVED" ? "Never arrived" : "Not in wallet"}</span>
        <div class="d"><span>Claimed from ${esc(c.counterparty || "unknown")}</span><span>not counted</span></div></div><div class="a void">${money(c.amount)}</div></div>`;
    }
    const e = row.e;
    const prov = e.verification === "VERIFIED" ? "ok" : e.verification === "DOCUMENT" ? "doc" : "self";
    const provLabel = { ok: "Verified", doc: "Document", self: "Self-reported" }[prov];
    const out = ["purchase", "expense", "payment_out", "drawing"].includes(e.type);
    const label = e.item || e.counterparty || e.type.replace("_", " ");
    return `<div class="item ${prov}"><div><div class="t">${esc(label)}</div>
      <div class="d"><span>${esc(e.date)}</span><span>${esc(e.type.replace("_", " "))}, ${esc(e.channel)}</span><span>${provLabel}</span></div></div>
      <div class="a ${out ? "out" : ""}">${out ? "−" : "+"}${money(e.amount).replace("−", "")}</div></div>`;
  }).join("");
}
function countUp(el, to) {
  el.classList.toggle("neg", to < 0);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || to == null) { el.textContent = money(to); return; }
  const t0 = performance.now(), dur = 700;
  const step = (now) => { const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = money(to * e); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
$$("#period button").forEach((b) => b.onclick = () => { PERIOD = b.dataset.p; $$("#period button").forEach((x) => x.classList.toggle("on", x === b)); loadBooks(); });

/* ---------------------------------------------------------------- Tax */
const TAX_QS = ["Ndinofanira kubhadhara mutero here?", "My landlord says he must report me to ZIMRA. What does that mean?",
  "How much is IMTT on EcoCash?", "Will I need tax compliance to renew my council licence?"];
$("#tax-chips").innerHTML = TAX_QS.map((q) => `<button class="chip" type="button">${esc(q)}</button>`).join("");
$$("#tax-chips .chip").forEach((b) => b.onclick = () => { $("#tax-text").value = b.textContent; $("#tax-ask").click(); });
$("#tax-ask").onclick = async () => {
  const text = $("#tax-text").value.trim(); if (!text) return;
  $("#tax-out").innerHTML = `<div class="typing" style="margin-top:12px"><span class="dots"><i></i><i></i><i></i></span>Checking the official texts</div>`;
  const r = await postJSON("/api/tax", { text, lang: LANG });
  const src = (r.sources || []).map((s) => `<li><b>${esc(s.id)}</b><span>${esc(s.title)}, ${esc(s.date)}</span></li>`).join("");
  $("#tax-out").innerHTML = `<div class="result answer ${r.answered ? "ok" : "grey"}">${esc(r.answer)}${src ? `<ul class="sources">${src}</ul>` : ""}<div class="guide">${esc(r.guidance)}</div>${r.note ? `<small>${esc(r.note)}</small>` : ""}</div>`;
};

/* ---------------------------------------------------------------- Passport */
async function loadPassport() {
  const p = await api("/api/passport");
  const f = p.features || {};
  const tiles = [
    [f.months_active ?? "–", "months with sales"], [money(f.avg_monthly_sales), "average monthly sales"],
    [Math.round((f.lowest_month_ratio || 0) * 100) + "%", "lowest month vs average"], [f.supplier_payment_months ?? "–", "months paying suppliers"],
    [Math.round((f.verified_share || 0) * 100) + "%", "sales verified by alerts"], [Math.round((f.self_reported_share || 0) * 100) + "%", "self-reported sales"],
  ];
  $("#pp-tiles").innerHTML = tiles.map(([v, l]) => `<div class="tile"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div></div>`).join("");
  $("#pp-summary").textContent = p.summary;
  const list = await api("/api/consents");
  $("#pp-list").innerHTML = list.map((c) => {
    const status = c.revoked_at ? ["p-grey", "Revoked"] : c.active ? ["p-green", "Active"] : ["p-grey", "Expired"];
    return `<div class="consent"><div class="r"><b>${esc(c.lender)}</b><span class="pill ${status[0]}">${status[1]}</span></div>
      <div class="d muted">Until ${esc(c.expires_at.slice(0, 10))}, viewed ${c.views.length} ${c.views.length === 1 ? "time" : "times"}</div>
      <div class="r" style="margin-top:8px">${c.active ? `<a href="/lender?token=${encodeURIComponent(c.token)}" target="_blank" rel="noopener">${icon("open")}Open lender view</a>
        <button class="btn danger" data-revoke="${c.id}">Revoke</button>` : ""}</div></div>`;
  }).join("");
  $$("[data-revoke]").forEach((b) => b.onclick = async () => { await api(`/api/consents/${b.dataset.revoke}/revoke`, { method: "POST" }); loadPassport(); });
}
$("#pp-share").onclick = async () => {
  const lender = $("#pp-lender").value.trim() || "Sample MFI";
  await postJSON("/api/consents", { lender, days: parseInt($("#pp-days").value, 10) });
  $("#pp-lender").value = ""; loadPassport();
};
$("#reset").onclick = async () => {
  if (!confirm("Reset all demo data?")) return;
  await api("/api/demo/reset", { method: "POST" });
  chat.innerHTML = emptyState();
  loadBooks(); loadPassport();
};

/* ---------------------------------------------------------------- tabs, language, start-up */
$$(".tabs button").forEach((b) => b.onclick = () => {
  $$(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
  $$(".tab").forEach((tab) => tab.classList.toggle("active", tab.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "books") loadBooks();
  if (b.dataset.tab === "passport") loadPassport();
});
$$(".langs button").forEach((b) => b.onclick = () => { LANG = b.dataset.lang; store.set("lang", LANG); applyLang(); });

(async function start() {
  chat.innerHTML = emptyState();
  applyLang();
  try {
    const s = await api("/api/status");
    STATUS = s;
    for (const m of [$("#mode"), $("#side-mode")]) {
      m.textContent = s.ai ? "CAIMEX live" : "Demo mode";
      m.className = "mode " + (s.ai ? "live" : "demo");
    }
    const md = s.models || {};
    const voice = md.omni || md.asr;
    const rows = [["Fast checks", md.fast], ["Judge and answers", md.strong], ["Backup", md.fallback], ["Receipt photos", md.vision]]
      .filter(([, v]) => v).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`);
    rows.push(`<dt>Voice notes</dt><dd class="${voice ? "" : "wait"}">${voice ? esc(voice) : SR ? "talk-to-type now (phone speech-to-text), CAIMEX audio model requested" : "waiting for a CAIMEX audio model"}</dd>`);
    if (s.ai && !voice) { $("#mic").title = "Talk to type: tap, speak, tap again"; $("#mic").setAttribute("aria-label", "Talk to type"); }
    $("#side-models").innerHTML = s.ai ? rows.join("") : `<dt>Mode</dt><dd>Offline demo with sample answers</dd>`;
  } catch { $("#mode").textContent = "Offline"; $("#side-mode").textContent = "Offline"; }
  loadSamples().catch(() => {});
  const shared = new URLSearchParams(location.search).get("shared");
  if (shared) { history.replaceState(null, "", "/"); sendText(shared); }
  flushQueue();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
})();
