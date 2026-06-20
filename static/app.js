// BenefitBridge front end: a guided stepper (number pickers, an income slider,
// and tap chips) that builds one profile, then a discovery screen and a
// review-and-confirm flow. The eligibility math and form filling happen on the
// server; this file only collects answers and renders results.

// --- Option lists (must match the keys in profile.py exactly) ---------------

const INCOME_BANDS = [
  "$0", "$1 – $1,000", "$1,001 – $2,000", "$2,001 – $3,000",
  "$3,001 – $4,000", "$4,001 – $5,000", "$5,001 – $7,500", "$7,500+",
];
const ASSET_BANDS = [
  "Less than $1,000", "$1,000 – $2,500", "$2,500 – $5,000", "More than $5,000",
];
const STATES = [
  "AL","AK","AZ","AR","CA","CO","CT","DE","DC","FL","GA","HI","ID","IL","IN",
  "IA","KS","KY","LA","ME","MD","MA","MI","MN","MS","MO","MT","NE","NV","NH",
  "NJ","NM","NY","NC","ND","OH","OK","OR","PA","RI","SC","SD","TN","TX","UT",
  "VT","VA","WA","WV","WI","WY",
];

// The single profile we build up as the user steps through.
const profile = {
  household_size: 1,
  income_band: "$1,001 – $2,000",
  income_period: "monthly",
  state: "CA",
  children_under_19: 0,
  has_earned_income: false,
  filing_status: "not_filing",
  has_valid_ssn: true,
  anyone_pregnant: false,
  anyone_senior: false,
  anyone_disabled: false,
  is_citizen_or_qualified: true,
  asset_band: "Less than $1,000",
  pays_dependent_care: false,
  high_housing_costs: false,
  notes: "",
};

// --- Step definitions -------------------------------------------------------
// Each step renders one question into #step-container and writes to `profile`.

const FILING_OPTIONS = [
  ["single", "Single"],
  ["married_jointly", "Married, filing together"],
  ["head_of_household", "Head of household"],
  ["not_filing", "Not filing taxes"],
];

const steps = [
  { key: "household_size", q: "How many people live and eat together in your home?",
    help: "Count yourself and everyone you share meals and bills with.",
    render: (el) => numberPicker(el, "household_size", 1, 12) },

  { key: "income", q: "About how much income does your household get?",
    help: "Drag the slider to the range that fits. A range is fine — no exact number needed.",
    render: (el) => incomeStep(el) },

  { key: "state", q: "Which state do you live in?",
    help: "Programs and limits vary by state.",
    render: (el) => dropdown(el, "state", STATES) },

  { key: "children_under_19", q: "How many children under 19 live with you?",
    help: "Include any children you care for.",
    render: (el) => numberPicker(el, "children_under_19", 0, 10) },

  { key: "has_earned_income", q: "Did you (or your spouse) earn money from a job or self-employment this year?",
    help: "This includes gig work, part-time jobs, and being paid in cash.",
    render: (el) => yesNo(el, "has_earned_income") },

  { key: "filing_status", q: "How do you file your taxes?",
    help: "Your best guess is fine.",
    render: (el) => chips(el, "filing_status", FILING_OPTIONS) },

  { key: "has_valid_ssn", q: "Do you have a Social Security number that's valid for work?",
    help: "Needed for some tax credits.",
    render: (el) => yesNo(el, "has_valid_ssn") },

  { key: "anyone_pregnant", q: "Is anyone in your household pregnant?",
    help: "Pregnancy can open up more health coverage.",
    render: (el) => yesNo(el, "anyone_pregnant") },

  { key: "anyone_senior", q: "Is anyone in your household age 60 or older?",
    help: "Older adults often qualify for more — and are the most likely to miss it.",
    render: (el) => yesNo(el, "anyone_senior") },

  { key: "anyone_disabled", q: "Does anyone have a disability, or get SSI or SSDI?",
    help: "This can raise income limits in your favor.",
    render: (el) => yesNo(el, "anyone_disabled") },

  { key: "is_citizen_or_qualified", q: "Are you a U.S. citizen or a qualified non-citizen?",
    help: "Many non-citizens, and most children, still qualify. If unsure, choose Yes — we'll flag it to check.",
    render: (el) => yesNo(el, "is_citizen_or_qualified") },

  { key: "asset_band", q: "About how much do you have in savings, cash, and bank accounts?",
    help: "A rough range is fine.",
    render: (el) => slider(el, "asset_band", ASSET_BANDS) },

  { key: "pays_dependent_care", q: "Do you pay for child or dependent care so you can work?",
    help: "These costs can lower the income that counts against you.",
    render: (el) => yesNo(el, "pays_dependent_care") },

  { key: "high_housing_costs", q: "Do you have high rent, mortgage, or utility costs?",
    help: "High housing costs can help you qualify for food assistance.",
    render: (el) => yesNo(el, "high_housing_costs") },

  { key: "notes", q: "Anything else about your situation? (optional)",
    help: "Write in your own words. You can also skip this.",
    render: (el) => notesField(el) },
];

let current = 0;

// --- Control builders -------------------------------------------------------

function numberPicker(el, key, min, max) {
  const wrap = div("number-picker");
  const minus = button("−", "round-btn");
  const value = document.createElement("span");
  value.className = "number-value";
  const plus = button("+", "round-btn");
  const sync = () => { value.textContent = profile[key]; };
  minus.onclick = () => { profile[key] = Math.max(min, profile[key] - 1); sync(); };
  plus.onclick = () => { profile[key] = Math.min(max, profile[key] + 1); sync(); };
  sync();
  wrap.append(minus, value, plus);
  el.appendChild(wrap);
}

function slider(el, key, bands) {
  const wrap = div("slider-wrap");
  const label = div("slider-label");
  const input = document.createElement("input");
  input.type = "range";
  input.min = 0; input.max = bands.length - 1; input.step = 1;
  input.value = Math.max(0, bands.indexOf(profile[key]));
  const sync = () => {
    const band = bands[Number(input.value)];
    profile[key] = band;
    label.textContent = band;
  };
  input.oninput = sync;
  sync();
  wrap.append(label, input);
  el.appendChild(wrap);
}

function incomeStep(el) {
  slider(el, "income_band", INCOME_BANDS);
  const periodWrap = div("chips");
  const periodLabel = document.createElement("p");
  periodLabel.className = "sub-q";
  periodLabel.textContent = "Is that per month or per year?";
  [["monthly", "Per month"], ["yearly", "Per year"]].forEach(([val, text]) => {
    const chip = button(text, "chip");
    if (profile.income_period === val) chip.classList.add("selected");
    chip.onclick = () => {
      profile.income_period = val;
      [...periodWrap.children].forEach((c) => c.classList.remove("selected"));
      chip.classList.add("selected");
    };
    periodWrap.appendChild(chip);
  });
  el.append(periodLabel, periodWrap);
}

function chips(el, key, options) {
  const wrap = div("chips");
  options.forEach(([val, text]) => {
    const chip = button(text, "chip");
    if (profile[key] === val) chip.classList.add("selected");
    chip.onclick = () => {
      profile[key] = val;
      [...wrap.children].forEach((c) => c.classList.remove("selected"));
      chip.classList.add("selected");
    };
    wrap.appendChild(chip);
  });
  el.appendChild(wrap);
}

function yesNo(el, key) {
  chips(el, key, [[true, "Yes"], [false, "No"]]);
  // chips() compares with ===; booleans compare fine, but value list uses
  // actual booleans so selection state is correct.
}

function dropdown(el, key, options) {
  const select = document.createElement("select");
  select.className = "dropdown";
  options.forEach((opt) => {
    const o = document.createElement("option");
    o.value = opt; o.textContent = opt;
    if (profile[key] === opt) o.selected = true;
    select.appendChild(o);
  });
  select.onchange = () => { profile[key] = select.value; };
  el.appendChild(select);
}

function notesField(el) {
  const ta = document.createElement("textarea");
  ta.className = "notes-field";
  ta.rows = 3;
  ta.placeholder = "For example: I lost my job last month, or I care for my elderly mother.";
  ta.value = profile.notes;
  ta.oninput = () => { profile.notes = ta.value; };
  el.appendChild(ta);
}

// --- Stepper navigation -----------------------------------------------------

const stepContainer = document.getElementById("step-container");
const backBtn = document.getElementById("back-btn");
const nextBtn = document.getElementById("next-btn");
const submitBtn = document.getElementById("submit-btn");
const progressBar = document.getElementById("progress-bar");
const stepCounter = document.getElementById("step-counter");

function renderStep() {
  const step = steps[current];
  stepContainer.innerHTML = "";

  const q = document.createElement("h2");
  q.className = "question";
  q.textContent = step.q;
  const help = document.createElement("p");
  help.className = "help";
  help.textContent = step.help;
  stepContainer.append(q, help);

  const controlEl = div("control");
  step.render(controlEl);
  stepContainer.appendChild(controlEl);

  backBtn.hidden = current === 0;
  const last = current === steps.length - 1;
  nextBtn.hidden = last;
  submitBtn.hidden = !last;

  const pct = Math.round(((current + 1) / steps.length) * 100);
  progressBar.style.width = `${pct}%`;
  stepCounter.textContent = `Question ${current + 1} of ${steps.length}`;
}

nextBtn.onclick = () => { if (current < steps.length - 1) { current++; renderStep(); } };
backBtn.onclick = () => { if (current > 0) { current--; renderStep(); } };
submitBtn.onclick = submitProfile;

// --- Screening + results ----------------------------------------------------

const intakeEl = document.getElementById("intake");
const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");
const programListEl = document.getElementById("program-list");
let lastPrograms = [];

async function submitProfile() {
  showStatus("Finding every program you may qualify for…", "working");
  intakeEl.hidden = true;

  try {
    const res = await fetch("/api/screen", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    });
    const payload = await res.json();
    if (!res.ok) {
      showStatus(payload.error || "Something went wrong. Please try again.", "error");
      intakeEl.hidden = false;
      return;
    }
    statusEl.hidden = true;
    renderResults(payload);
  } catch (err) {
    showStatus("Could not reach the server. Please try again.", "error");
    intakeEl.hidden = false;
  }
}

function renderResults(payload) {
  lastPrograms = payload.programs;
  document.getElementById("results-intro").textContent =
    payload.intro || "Here is what you may qualify for";
  programListEl.innerHTML = "";

  payload.programs.forEach((p, i) => {
    const li = document.createElement("li");
    li.className = `program verdict-${p.verdict}`;

    const head = div("program-head");
    const name = document.createElement("h3");
    name.textContent = p.name;
    const badge = document.createElement("span");
    badge.className = `verdict-badge ${p.verdict}`;
    badge.textContent = verdictLabel(p.verdict);
    head.append(name, badge);

    const value = document.createElement("p");
    value.className = "program-value";
    value.textContent = formatValue(p);

    li.append(head, value);

    if (p.commonly_missed) {
      const tag = div("missed-tag");
      tag.textContent = "★ People often miss this one";
      li.appendChild(tag);
    }

    const explain = document.createElement("p");
    explain.className = "program-explain";
    explain.textContent = p.friendly_explanation;
    li.appendChild(explain);

    const why = document.createElement("details");
    const sum = document.createElement("summary");
    sum.textContent = "Why?";
    why.appendChild(sum);
    p.reasons.forEach((r) => {
      const rp = document.createElement("p");
      rp.className = "reason";
      rp.textContent = r;
      why.appendChild(rp);
    });
    const cite = document.createElement("p");
    cite.className = "criteria-note";
    cite.textContent = p.criteria_note;
    why.appendChild(cite);
    li.appendChild(why);

    if (p.verdict !== "unlikely") {
      const cta = button("Prepare my application →", "prepare-btn");
      cta.onclick = () => openReview(i);
      li.appendChild(cta);
    }

    programListEl.appendChild(li);
  });

  resultsEl.hidden = false;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// --- Review & confirm -------------------------------------------------------

const reviewEl = document.getElementById("review");
let activeProgram = null;

function openReview(index) {
  const p = lastPrograms[index];
  activeProgram = p.program;

  document.getElementById("review-program-name").textContent = p.name;
  const docs = document.getElementById("review-documents");
  docs.innerHTML = "";
  (p.documents_needed || []).forEach((d, i) => {
    const li = document.createElement("li");
    li.className = "checklist-item";
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.id = `doc-${i}`;
    const label = document.createElement("label");
    label.htmlFor = `doc-${i}`;
    label.textContent = d;
    li.append(cb, label);
    docs.appendChild(li);
  });

  document.getElementById("confirm-note").hidden = true;
  resultsEl.hidden = true;
  reviewEl.hidden = false;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.getElementById("download-btn").onclick = async () => {
  const res = await fetch(`/api/form/${activeProgram}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
  if (!res.ok) { alert("Could not build the form. Please try again."); return; }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `benefitbridge-${activeProgram}-application.pdf`;
  a.click();
  URL.revokeObjectURL(url);
};

document.getElementById("confirm-btn").onclick = () => {
  document.getElementById("confirm-note").hidden = false;
};
document.getElementById("back-to-results").onclick = () => {
  reviewEl.hidden = true;
  resultsEl.hidden = false;
};
document.getElementById("restart-btn").onclick = () => location.reload();

// --- Helpers ----------------------------------------------------------------

function verdictLabel(v) {
  return { likely: "Likely qualify", maybe: "Maybe", unlikely: "Less likely" }[v] || v;
}

function formatValue(p) {
  const v = `$${p.estimated_value.toLocaleString()}`;
  if (p.value_period === "monthly") return `Worth about ${v} per month`;
  if (p.value_period === "yearly") return `Worth about ${v} per year`;
  return `Worth up to ${v} at tax time`;
}

function showStatus(message, kind) {
  statusEl.textContent = message;
  statusEl.className = `status ${kind}`;
  statusEl.hidden = false;
}

function div(cls) { const d = document.createElement("div"); d.className = cls; return d; }
function button(text, cls) {
  const b = document.createElement("button");
  b.type = "button"; b.className = cls; b.textContent = text;
  return b;
}

renderStep();
