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
let ME = { demo: true };
let PAYMODE = "mine";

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
  mode_mine: { en: "My wallet", sn: "Wallet yangu", nd: "Iwalethi yami" },
  mode_other: { en: "Someone else’s", sn: "Yemumwe munhu", nd: "Okomunye umuntu" },
  pay_save: { en: "Add it to my books if it checks out", sn: "Iise mubhuku rangu kana yaenderana", nd: "Kufake ebhukwini lami nxa kuhambelana" },
  pay_sub_other: { en: "Checking for a friend or family member? TendekAI checks the message itself. Only their own balance can prove it.",
                   sn: "Uri kuongororera shamwari kana hama? TendekAI inoongorora meseji yacho. Balance yavo chete ndiyo inoratidza chokwadi.",
                   nd: "Uhlolela umngane kumbe isihlobo? UTendekAI uhlola umlayezo ngokwawo. Yibhalansi yabo kuphela engaqinisekisa." },
  pop_q: { en: "Check a proof of payment", sn: "Ongorora uchapupu hwekubhadhara", nd: "Hlola ubufakazi benkokhelo" },
  pop_sub: { en: "A screenshot, PDF or text from EcoCash, OneMoney, InnBucks, O’mari, Mukuru or a bank (ZIPIT, RTGS). A POP is not money until it shows in your own account.",
             sn: "Screenshot, PDF kana mavara kubva kuEcoCash, OneMoney, InnBucks, O’mari, Mukuru kana bhanga (ZIPIT, RTGS). POP haisi mari kusvikira yaonekwa muakaunti yako.",
             nd: "I-screenshot, i-PDF kumbe umbhalo ovela ku-EcoCash, OneMoney, InnBucks, O’mari, Mukuru kumbe ebhange (ZIPIT, RTGS). I-POP kayisiyo imali ize ibonakale ku-akhawunti yakho." },
  pop_ph: { en: "Paste the POP text, or add a file", sn: "Isa mavara ePOP, kana wedzera faira", nd: "Faka umbhalo we-POP, kumbe ufake ifayili" },
  pop_file: { en: "Add screenshot or PDF", sn: "Wedzera screenshot kana PDF", nd: "Faka i-screenshot kumbe i-PDF" },
  pop_btn: { en: "Check POP", sn: "Ongorora POP", nd: "Hlola i-POP" },
  pop_save: { en: "Wait for the money and match it automatically", sn: "Mirira mari uye uienzanise yega", nd: "Linda imali uyihambelanise ngokwayo" },
  st_q: { en: "Import a statement", sn: "Isa statement", nd: "Faka isitatimende" },
  st_sub: { en: "The strongest proof: a CSV or PDF statement from EcoCash or your bank confirms payments, catches fakes and fills the gaps.",
            sn: "Uchapupu hwakasimba: statement yeCSV kana PDF kubva kuEcoCash kana bhanga inosimbisa mari, inobata dzenhema uye inozadza zvakashaikwa.",
            nd: "Ubufakazi obuqinileyo: isitatimende se-CSV kumbe i-PDF esivela ku-EcoCash kumbe ebhange siqinisekisa izinkokhelo, sibambe ezamanga sigcwalise okusilelayo." },
  st_file: { en: "Choose CSV or PDF", sn: "Sarudza CSV kana PDF", nd: "Khetha i-CSV kumbe i-PDF" },
  st_sample: { en: "Try the sample statement", sn: "Edza statement yemuenzaniso", nd: "Zama isitatimende sesibonelo" },
  settings: { en: "Business settings", sn: "Zvirongwa zvebhizinesi", nd: "Izilungiselelo zebhizinisi" },
  business: { en: "Business", sn: "Bhizinesi", nd: "Ibhizinisi" }, personal: { en: "Personal", sn: "Zvangu", nd: "Okwami" },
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
  VERIFIED: ["p-green", "Verified", "ok"], ANCHOR: ["p-sky", "Starting balance", "doc"],
  UNCONFIRMED: ["p-amber", "Not confirmed yet", "warn"], UNMATCHED: ["p-amber", "Not confirmed yet", "warn"],
  FAKE: ["p-red", "Fake message", "bad"], NEVER_ARRIVED: ["p-red", "Never arrived", "bad"],
  DUPLICATE: ["p-grey", "Already booked", "self"], NO_BALANCE: ["p-amber", "Can’t check", "warn"],
  OTHER_OK: ["p-green", "No warning signs", "ok"], OTHER_WARN: ["p-amber", "Be careful", "warn"], OTHER_FAKE: ["p-red", "Fake message", "bad"],
};
const POPS = {
  POP_PENDING: ["p-amber", "POP: waiting for the money", "warn"], POP_ALREADY_IN: ["p-green", "Money is in", "ok"],
  POP_WRONG_ACCOUNT: ["p-red", "Wrong account", "bad"], POP_REUSED: ["p-red", "Reused POP", "bad"],
  POP_DUPLICATE: ["p-grey", "Already checked", "self"], POP_NO_AMOUNT: ["p-grey", "Can’t read", "self"],
};
const RAILS = { ecocash: "EcoCash", onemoney: "OneMoney", innbucks: "InnBucks", omari: "O’mari", telecash: "Telecash", mukuru: "Mukuru", bank: "Bank", cash: "Cash", other: "Other" };

function scopeButtons(id, scope, who) {
  if (!id || scope !== "review") return "";
  return `<div class="scope-btns" data-scope-box="${id}"><button class="btn sm" data-act="scope" data-id="${id}" data-scope="business" data-who="${esc(who || "")}">${esc(t("business"))}</button>
    <button class="btn sm" data-act="scope" data-id="${id}" data-scope="personal" data-who="${esc(who || "")}">${esc(t("personal"))}</button></div>`;
}
function anchorForm(c) {
  if (!["UNCONFIRMED", "NO_BALANCE"].includes(c.status) || c.rail && c.rail !== "ecocash") return "";
  return `<form class="inline-form" data-act="anchor"><input type="number" step="0.01" inputmode="decimal" placeholder="My real balance, e.g. ${c.stated ?? "71.00"}" aria-label="My real balance">
    <button class="btn sm primary" type="submit">I checked</button></form>`;
}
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
    const rail = c.rail && c.rail !== "ecocash" ? `<span class="find" style="margin:0">${esc(RAILS[c.rail] || c.rail)}</span>` : "";
    const flags = (c.flags || []).length && ["UNCONFIRMED", "NO_BALANCE"].includes(c.status) ? `<ul class="flaglist">${c.flags.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>` : "";
    return [`cardmsg ${cls}`, `<div class="head"><span class="pill ${pc}">${label}</span>${rail}<span class="amt">${sign}${money(c.amount).replace("−", "")}</span></div>
      <div>${esc(c.message)}</div>${flags}${anchorForm(c)}${scopeButtons(c.entry_id, c.scope, c.counterparty)}`];
  }
  if (c.type === "resolved") {
    const map = { never: ["bad", "p-red", "Never arrived"], confirmed: ["ok", "p-green", "Confirmed"], pop: ["ok", "p-green", "POP confirmed"] };
    const [cls, pc, label] = map[c.kind] || map.never;
    return [`cardmsg ${cls}`, `<div class="head"><span class="pill ${pc}">${label}</span></div><div>${esc(c.message)}</div>`];
  }
  if (c.type === "pop") {
    const [pc, label, cls] = POPS[c.status] || ["p-grey", c.status, ""];
    const f = c.fields || {};
    const rows = [["Amount", f.amount != null ? money(f.amount) : null], ["From", f.payer], ["Channel", (RAILS[f.rail] || f.rail || "") + (f.method ? " · " + f.method : "")],
      ["Reference", f.reference], ["Paid to", f.payee_account_last_digits ? "account …" + f.payee_account_last_digits : f.payee_name], ["Date", f.date]]
      .filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
    return [`cardmsg ${cls}`, `<div class="head"><span class="pill ${pc}">${label}</span>${f.amount != null ? `<span class="amt">${money(f.amount)}</span>` : ""}</div>
      <div>${esc(c.message)}</div>${rows ? `<dl class="fields">${rows}</dl>` : ""}`];
  }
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
  s.alerts.forEach((a) => add(a, ["fake", "impossible"].includes(a.key) ? "fake" : "alert"));
  s.notes.forEach((n) => add(n, ""));
  s.documents.forEach((d) => add(d, "doc"));
  window.SAMPLES = s;
  $("#pop-chips").innerHTML = "";
  (s.pops || []).forEach((p) => {
    const b = document.createElement("button"); b.type = "button"; b.className = "chip " + (p.key === "zipit" ? "alert" : "fake"); b.textContent = p.label;
    b.onclick = () => { $("#pop-text").value = p.text; };
    $("#pop-chips").appendChild(b);
  });
}

/* ---------------------------------------------------------------- Check tab */
function result(el, cls, pillCls, pillText, msg, extra = "") {
  el.innerHTML = `<div class="result ${cls}"><div class="top-line"><span class="pill ${pillCls}">${esc(pillText)}</span></div>${esc(msg)}${extra}</div>`;
}
$$("#pay-mode button").forEach((b) => b.onclick = () => {
  PAYMODE = b.dataset.m;
  $$("#pay-mode button").forEach((x) => x.classList.toggle("on", x === b));
  $("#pay-save-row").hidden = PAYMODE === "other";
  $("[data-i18n=pay_sub]").textContent = PAYMODE === "other" ? t("pay_sub_other") : t("pay_sub");
  $("#pay-out").innerHTML = "";
});
$("#pay-check").onclick = async () => {
  const text = $("#pay-text").value.trim(); if (!text) return;
  $("#pay-out").innerHTML = `<div class="typing"><span class="dots"><i></i><i></i><i></i></span>${PAYMODE === "other" ? "Checking the message" : "Checking your balance chain"}</div>`;
  try {
    const r = await postJSON("/api/check/payment", { text, mode: PAYMODE, save: $("#pay-save").checked, lang: LANG });
    const out = $("#pay-out"); out.innerHTML = ""; renderCards(r.cards, out);
  } catch (e) { $("#pay-out").innerHTML = `<div class="result grey">${esc(e.message)}</div>`; }
};

/* proof of payment (any channel) */
$("#pop-file").addEventListener("change", () => { const f = $("#pop-file").files[0]; $("#pop-file-name").textContent = f ? f.name : t("pop_file"); });
$("#pop-check").onclick = async () => {
  const f = $("#pop-file").files[0], text = $("#pop-text").value.trim();
  if (!f && !text) return;
  const fd = new FormData(); if (f) fd.append("file", f); fd.append("text", text); fd.append("lang", LANG); fd.append("save", $("#pop-save").checked ? "true" : "false");
  $("#pop-out").innerHTML = `<div class="typing"><span class="dots"><i></i><i></i><i></i></span>Reading the POP</div>`;
  try { const r = await api("/api/pop", { method: "POST", body: fd }); const out = $("#pop-out"); out.innerHTML = ""; renderCards(r.cards, out); }
  catch (e) { $("#pop-out").innerHTML = `<div class="result grey">${esc(e.message)}</div>`; }
  $("#pop-file").value = ""; $("#pop-file-name").textContent = t("pop_file");
};

/* card actions: sort business/personal, "I checked my balance" */
function toast(msg) { const el = $("#toast"); el.textContent = msg; el.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("on"), 2600); }
document.addEventListener("click", async (ev) => {
  const b = ev.target.closest("[data-act=scope]"); if (!b) return;
  ev.preventDefault();
  const who = b.dataset.who;
  try {
    const r = await postJSON(`/api/entries/${b.dataset.id}/scope`, { scope: b.dataset.scope, remember: !!who });
    const box = b.closest("[data-scope-box]"); if (box) box.innerHTML = `<span class="scope-chip ${r.scope}">${esc(t(r.scope))}</span>`;
    toast(r.remembered ? `Saved. ${who} will be ${r.scope} from now on${r.changed > 1 ? ` (${r.changed - 1} more sorted)` : ""}.` : `Saved as ${r.scope}.`);
    if ($("#tab-books").classList.contains("active")) loadBooks();
  } catch (e) { toast(e.message); }
});
document.addEventListener("submit", async (ev) => {
  const form = ev.target.closest("form[data-act=anchor]"); if (!form) return;
  ev.preventDefault();
  const bal = parseFloat(form.querySelector("input").value); if (isNaN(bal)) return;
  const r = await postJSON("/api/wallet/anchor", { balance: bal, lang: LANG });
  const holder = form.parentElement.parentElement;
  form.remove();
  const cards = [...r.never.map((m) => ({ type: "resolved", kind: "never", message: m })), ...r.confirmed.map((m) => ({ type: "resolved", kind: "confirmed", message: m }))];
  if (!cards.length) cards.push({ type: "info", message: `Balance saved: ${money(r.balance)}. It doesn’t match this message, so don’t release the goods yet.` });
  renderCards(cards, holder === chat ? chat : holder);
});
$("#anchor-btn").onclick = async () => {
  const bal = parseFloat($("#anchor-bal").value); if (isNaN(bal)) return;
  const r = await postJSON("/api/wallet/anchor", { balance: bal, lang: LANG });
  $("#anchor-out").innerHTML = `<div class="result ok">Balance saved: ${money(r.balance)}${[...r.confirmed, ...r.never].map((c) => `<small>${esc(c)}</small>`).join("")}</div>`;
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
  const waiting = [s.pending_claims ? `${s.pending_claims} payment message${s.pending_claims > 1 ? "s" : ""} not confirmed yet` : "",
    s.pending_pops ? `${s.pending_pops} POP${s.pending_pops > 1 ? "s" : ""} waiting for the money` : ""].filter(Boolean).join(" · ");
  $("#b-pending").innerHTML = waiting ? `${icon("alert")}<span>${waiting}</span>` : "";
  $("#b-sort").innerHTML = s.to_sort ? `${icon("alert")}<span>${s.to_sort} transaction${s.to_sort > 1 ? "s" : ""} to sort: tap Business or Personal. Only business money counts in profit and the passport.</span>` : "";
  $("#b-note").textContent = s.tariff_note;
  const r = await api("/api/entries?limit=25");
  const rows = [
    ...r.entries.map((e) => ({ at: e.created_at, kind: "e", e })),
    ...r.claims.filter((c) => c.status !== "CONFIRMED").map((c) => ({ at: c.created_at, kind: "c", c })),
  ].sort((a, b) => (a.at < b.at ? 1 : -1)).slice(0, 25);
  $("#b-list").innerHTML = rows.map((row) => {
    if (row.kind === "c") {
      const c = row.c;
      const lab = c.kind === "pop" ? (c.status === "PENDING" ? ["p-amber", "POP waiting", "review"] : ["p-red", "POP problem", "bad"])
        : c.status === "PENDING" ? ["p-amber", "Not confirmed yet", "review"] : c.status === "FAKE" ? ["p-red", "Fake message", "bad"] : ["p-red", "Never arrived", "bad"];
      return `<div class="item ${lab[2]}"><div><span class="pill ${lab[0]}">${lab[1]}</span>
        <div class="d"><span>${c.kind === "pop" ? "POP from" : "Claimed from"} ${esc(c.counterparty || "unknown")}</span><span>${esc(RAILS[c.rail] || c.rail || "")}</span><span>not counted</span></div></div><div class="a void">${money(c.amount)}</div></div>`;
    }
    const e = row.e;
    const prov = e.verification === "VERIFIED" ? "ok" : e.verification === "DOCUMENT" ? "doc" : "self";
    const provLabel = { ok: "Verified", doc: "Document", self: "Self-reported" }[prov];
    const out = ["purchase", "expense", "payment_out", "drawing"].includes(e.type);
    const label = e.item || e.counterparty || e.type.replace("_", " ");
    const scope = e.scope || "business";
    const scopeUI = scope === "review" ? scopeButtons(e.id, "review", e.counterparty)
      : `<button class="scope-chip ${scope}" data-act="scope" data-id="${e.id}" data-scope="${scope === "business" ? "personal" : "business"}" data-who="" title="Tap to change">${esc(t(scope))}</button>`;
    return `<div class="item ${scope === "business" ? prov : scope}"><div><div class="t">${esc(label)}</div>
      <div class="d"><span>${esc(e.date)}</span><span>${esc(e.type.replace("_", " "))}, ${esc(RAILS[e.channel] || e.channel)}</span><span>${provLabel}</span></div>
      ${scope === "review" ? scopeUI : ""}</div>
      <div class="acts"><div class="a ${out ? "out" : ""}">${out ? "−" : "+"}${money(e.amount).replace("−", "")}</div>${scope !== "review" ? scopeUI : ""}</div></div>`;
  }).join("");
}
function countUp(el, to) {
  el.classList.toggle("neg", to < 0);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || to == null) { el.textContent = money(to); return; }
  const t0 = performance.now(), dur = 700;
  const step = (now) => { const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = money(to * e); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
async function importStatement(file, name) {
  const fd = new FormData(); fd.append("file", file, name); fd.append("rail", $("#st-rail").value); fd.append("lang", LANG);
  $("#st-out").innerHTML = `<div class="typing"><span class="dots"><i></i><i></i><i></i></span>Reading the statement</div>`;
  try {
    const r = await api("/api/statement", { method: "POST", body: fd });
    if (!r.rows) { $("#st-out").innerHTML = `<div class="result grey">${esc(r.message)}</div>`; return; }
    $("#st-out").innerHTML = `<div class="st-sum"><div><b>${r.rows}</b><span>rows</span></div><div><b>${r.matched}</b><span>already in</span></div>
      <div><b>${r.confirmed}</b><span>confirmed</span></div><div><b>${r.new}</b><span>added</span></div></div>
      <div class="result ${r.never ? "bad" : "ok"}">${esc(r.message)}${r.notes.map((n) => `<small>${esc(n)}</small>`).join("")}</div>`;
    loadBooks();
  } catch (e) { $("#st-out").innerHTML = `<div class="result grey">${esc(e.message)}</div>`; }
}
$("#st-file").addEventListener("change", () => { const f = $("#st-file").files[0]; if (f) importStatement(f, f.name); $("#st-file").value = ""; });
$("#st-sample").onclick = async () => {
  const csv = await (await fetch("/api/samples/statement.csv")).text();
  $("#st-rail").value = "ecocash";
  importStatement(new Blob([csv], { type: "text/csv" }), "sample_ecocash_statement.csv");
};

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
  if (!ME.demo) return;
  if (!confirm("Reset all demo data?")) return;
  await api("/api/demo/reset", { method: "POST" });
  chat.innerHTML = emptyState();
  loadBooks(); loadPassport();
};

/* ---------------------------------------------------------------- accounts and settings */
function openSheet(title, html) {
  $("#sheet-title").textContent = title; $("#sheet-body").innerHTML = html; $("#sheet").hidden = false;
  setTimeout(() => $("#sheet-body input, #sheet-body select, #sheet-body button")?.focus(), 50);
}
function closeSheet() { $("#sheet").hidden = true; $("#sheet-body").innerHTML = ""; }
$("#sheet-close").onclick = closeSheet;
$("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") closeSheet(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#sheet").hidden) closeSheet(); });

async function loadMe() {
  try { ME = await api("/api/me"); } catch { ME = { demo: true }; }
  const b = ME.business || {};
  $("#shop-name").textContent = b.name || "TendekAI";
  $("#acct-tag").textContent = ME.demo ? "Demo shop · Log in or sign up" : `${ME.user.name} · Settings`;
  $("#reset").hidden = !ME.demo;
}
const BTYPES = ["tuckshop", "market stall", "salon", "hardware", "cross-border", "food", "clothing", "services", "other"];
const cap = (x) => x.charAt(0).toUpperCase() + x.slice(1);

function accRow(a = {}) {
  return `<div class="acc-row"><select name="rail">${Object.entries(RAILS).filter(([k]) => !["cash", "other"].includes(k)).map(([k, v]) => `<option value="${k}" ${a.rail === k ? "selected" : ""}>${v}</option>`).join("")}</select>
    <input name="label" placeholder="Name, e.g. CBZ" value="${esc(a.label || "")}"><input name="ref" placeholder="Last digits" inputmode="numeric" value="${esc((a.ref || "").replace("…", ""))}">
    <button type="button" class="icon-btn" data-del aria-label="Remove"><svg class="i"><use href="#i-x"/></svg></button></div>`;
}
function showSettings(wizard = false) {
  if (ME.demo) {
    openSheet("Demo shop", `<div class="demo-note">You’re in <b>Mai Rudo’s Tuckshop</b>, the public demo. Create your own account to keep your own books, add your EcoCash and bank accounts, and choose how money is sorted.</div>
      <div class="row wrap"><a class="btn primary" href="/signup">Create my account</a><a class="btn ghost" href="/login">Log in</a><button class="btn ghost" type="button" id="tour-demo">Show me around</button></div>`);
    $("#tour-demo").onclick = () => { closeSheet(); tourGo(0); };
    return;
  }
  const b = ME.business, st = b.settings || {};
  const accts = (st.accounts && st.accounts.length) ? st.accounts : [{ rail: "ecocash", label: "EcoCash wallet", ref: "" }];
  openSheet(wizard ? "Set up your business" : "Business settings", `
    ${wizard ? `<div class="demo-note">Welcome, ${esc(ME.user.name)}. Two minutes of setup lets TendekAI check proofs of payment and keep business and personal money apart.</div>` : ""}
    <form class="form" id="biz-form">
      <label>Business name<input name="name" required value="${esc(b.name)}"></label>
      <label>Type of business<select name="btype">${BTYPES.map((x) => `<option value="${x}" ${b.btype === x ? "selected" : ""}>${cap(x)}</option>`).join("")}</select></label>
      <label>Town or market<input name="town" value="${esc(b.town || "")}"></label>
      <h3>Where you receive money</h3>
      <span class="hint">Add every wallet or bank account customers pay into. Only the last digits are kept, so TendekAI can tell if a POP was paid to you.</span>
      <div id="acc-list">${accts.map(accRow).join("")}</div>
      <button type="button" class="btn sm" id="acc-add">+ Add an account</button>
      <h3>Money that comes into these accounts is</h3>
      <div class="radio-row">
        <label><input type="radio" name="incoming" value="business" ${st.incoming_default !== "ask" ? "checked" : ""}>All business</label>
        <label><input type="radio" name="incoming" value="ask" ${st.incoming_default === "ask" ? "checked" : ""}>Mixed: ask me</label>
      </div>
      <span class="hint">With “ask me”, TendekAI asks “business or personal?” and remembers each person you choose for.</span>
      <h3>Preferences</h3>
      <div class="row" style="margin-top:0">
        <label style="flex:1">Currency<select name="currency"><option value="USD" ${b.currency === "USD" ? "selected" : ""}>USD</option><option value="ZWG" ${b.currency === "ZWG" ? "selected" : ""}>ZiG</option></select></label>
        <label style="flex:1">Language<select name="lang"><option value="en">English</option><option value="sn" ${b.lang === "sn" ? "selected" : ""}>Shona</option><option value="nd" ${b.lang === "nd" ? "selected" : ""}>Ndebele</option></select></label>
      </div>
      <label>${wizard ? "Your EcoCash balance right now (optional)" : "Reset my EcoCash starting balance (optional)"}<input name="opening" type="number" step="0.01" inputmode="decimal" placeholder="e.g. 54.01">
        <span class="hint">Dial *151# to see it. TendekAI checks every new alert from this balance.</span></label>
      <div class="err" id="biz-err"></div>
      <button class="btn primary" type="submit">${wizard ? "Start my book" : "Save settings"}</button>
      ${wizard ? "" : `<button class="btn ghost" type="button" id="tour-again">Show me around</button><button class="btn danger" type="button" id="logout">Log out</button>`}
    </form>`);
  $("#acc-add").onclick = () => { if ($$("#acc-list .acc-row").length < 8) $("#acc-list").insertAdjacentHTML("beforeend", accRow({ rail: "bank" })); };
  $("#acc-list").addEventListener("click", (e) => { const d = e.target.closest("[data-del]"); if (d) d.parentElement.remove(); });
  $("#tour-again") && ($("#tour-again").onclick = () => { closeSheet(); tourGo(0); });
  $("#logout") && ($("#logout").onclick = async () => { await api("/api/auth/logout", { method: "POST" }).catch(() => {}); location.href = "/login?out=1"; });
  $("#biz-form").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target.elements;
    const accounts = $$("#acc-list .acc-row").map((r) => ({ rail: r.querySelector("[name=rail]").value, label: r.querySelector("[name=label]").value,
      ref: r.querySelector("[name=ref]").value })).filter((a) => a.ref || a.label);
    const body = { name: f.name.value, btype: f.btype.value, town: f.town.value, currency: f.currency.value, lang: f.lang.value,
      settings: { accounts, incoming_default: f.incoming.value } };
    if (f.opening.value !== "") body.opening_balance = parseFloat(f.opening.value);
    try {
      await api("/api/me/business", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (f.lang.value !== LANG) { LANG = f.lang.value; store.set("lang", LANG); applyLang(); }
      await loadMe(); closeSheet();
      afterSwitch(wizard ? `Your book is ready, ${ME.user.name}. Share an EcoCash SMS, check a POP, or import a statement to begin.` : "Settings saved.");
      if (wizard) maybeTour();
    } catch (err) { $("#biz-err").textContent = err.message; }
  };
}
function afterSwitch(msg) {
  chat.innerHTML = emptyState();
  renderCards([{ type: "info", message: msg }]);
  if ($("#tab-books").classList.contains("active")) loadBooks();
  if ($("#tab-passport").classList.contains("active")) loadPassport();
}
$("#acct-btn").onclick = () => (ME.demo ? (location.href = "/signup") : showSettings());
$("#settings-btn").onclick = () => showSettings();


/* ---------------------------------------------------------------- show me around (optional tour after log-in) */
const TOUR = [
  { sel: "#composer", tab: "bhuku", title: "Share or say it", text: "Paste an EcoCash SMS or a proof of payment, or tap the mic and speak." },
  { sel: '.tabs button[data-tab="check"]', tab: "check", title: "Check before goods leave", text: "Test any payment message or POP, yours or someone else’s." },
  { sel: '.tabs button[data-tab="books"]', tab: "books", title: "Your books", text: "Profit, statements, and business or personal money." },
  { sel: '.tabs button[data-tab="tax"]', tab: "tax", title: "Tax help", text: "Answers from official ZIMRA texts." },
  { sel: '.tabs button[data-tab="passport"]', tab: "passport", title: "Get bankable", text: "Share your record with a lender you choose." },
  { sel: "#acct-btn", tab: "bhuku", title: "Your business", text: "Accounts, language and settings live here." },
];
let tourAt = -1;
function tourLayer() {
  let t = $("#tour");
  if (t) return t;
  $(".phone").insertAdjacentHTML("beforeend", `<div class="tour" id="tour" hidden>
    <div class="tour-hole" aria-hidden="true"></div>
    <div class="tour-card" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      <div class="tour-ic" aria-hidden="true"><svg class="i"><use href="#i-mark"/></svg></div>
      <div class="tour-dots" aria-hidden="true">${TOUR.map(() => "<i></i>").join("")}</div>
      <h3 id="tour-title"></h3><p id="tour-text"></p>
      <div class="tour-acts"></div>
    </div></div>`);
  t = $("#tour");
  t.addEventListener("click", (e) => {
    const b = e.target.closest("[data-t]"); if (!b) return;
    const a = b.dataset.t;
    if (a === "start") tourGo(0); else if (a === "next") tourGo(tourAt + 1); else if (a === "back") tourGo(tourAt - 1); else tourEnd();
  });
  addEventListener("resize", () => { if (!t.hidden) tourPlace(); });
  document.addEventListener("keydown", (e) => { if (!t.hidden && e.key === "Escape") tourEnd(); });
  return t;
}
function showTab(name) { const b = $(`.tabs button[data-tab="${name}"]`); if (b && !b.classList.contains("on")) b.click(); }
function tourPrompt() {
  const t = tourLayer(); tourAt = -1; t.hidden = false; t.classList.add("ask");
  $("#tour-title").textContent = "Show me around?";
  $("#tour-text").textContent = "A quick tour of TendekAI. Under a minute.";
  $(".tour-acts").innerHTML = `<button class="btn primary" data-t="start">Show me around</button><button class="btn ghost" data-t="end">Not now</button>`;
  tourPlace(); $('[data-t="start"]').focus();
}
function tourGo(i) {
  if (i < 0) i = 0;
  if (i >= TOUR.length) return tourEnd(true);
  const t = tourLayer(); tourAt = i; t.hidden = false; t.classList.remove("ask");
  const st = TOUR[i]; showTab(st.tab);
  $("#tour-title").textContent = st.title; $("#tour-text").textContent = st.text;
  $$(".tour-dots i").forEach((d, k) => d.classList.toggle("on", k === i));
  $(".tour-acts").innerHTML = `<button class="btn ghost" data-t="end">Skip</button><span></span>
    ${i ? `<button class="btn" data-t="back">Back</button>` : ""}<button class="btn primary" data-t="next">${i === TOUR.length - 1 ? "Done" : "Next"}</button>`;
  requestAnimationFrame(() => { tourPlace(); $('[data-t="next"]').focus(); });
}
function tourPlace() {
  const t = $("#tour"), hole = $(".tour-hole"), card = $(".tour-card");
  if (tourAt < 0) { hole.style.cssText = ""; card.style.top = ""; card.style.bottom = "18px"; return; }
  const el = $(TOUR[tourAt].sel), P = t.getBoundingClientRect();
  if (!el) return tourGo(tourAt + 1);
  const r = el.getBoundingClientRect(), pad = 6;
  Object.assign(hole.style, { left: r.left - P.left - pad + "px", top: r.top - P.top - pad + "px", width: r.width + pad * 2 + "px", height: r.height + pad * 2 + "px" });
  const below = (r.top + r.height / 2 - P.top) < P.height / 2;
  card.style.top = below ? r.bottom - P.top + pad + 14 + "px" : "";
  card.style.bottom = below ? "" : P.bottom - r.top + pad + 14 + "px";
}
function tourEnd(done) {
  store.set("tour_seen", true);
  const t = $("#tour"); if (t) t.hidden = true;
  showTab("bhuku");
  if (done) renderCards([{ type: "info", message: "You’re set. Share your first EcoCash SMS or tap Demo samples to try one." }]);
}
$("#side-tour") && ($("#side-tour").onclick = () => tourGo(0));
const maybeTour = () => { if (!store.get("tour_seen", false)) setTimeout(tourPrompt, 400); };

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
  const params = new URLSearchParams(location.search);
  loadMe().then(() => {
    if (params.get("setup") && !ME.demo) { history.replaceState(null, "", "/app"); showSettings(true); }
    else if (params.get("tour")) { history.replaceState(null, "", "/app"); if (!ME.demo) maybeTour(); }
  });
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
  const shared = params.get("shared");
  if (shared) { history.replaceState(null, "", "/app"); sendText(shared); }
  flushQueue();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
})();
