# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

**BenefitBridge** — a Flask + Claude web app. A user answers a short, plain-language
stepper once; the app screens them against four assistance programs (SNAP, Medicaid,
TANF, EITC), shows what they likely qualify for (including the ones people commonly
miss), and pre-fills the official application PDFs from that single profile — ready
for the user to review, complete, and submit themselves.

The design point: it's a **hybrid** tool. A deterministic rules layer owns every number
the user is told to trust; Claude does only the language work (guiding intake,
normalizing free-text, writing plain-language explanations). This mirrors the
`energy-watchdog` sibling and satisfies the brief's rule: *keep eligibility
deterministic; never let the model guess thresholds.*

## Architecture

```
templates/index.html + static/* (guided stepper → results → review/confirm)
        │  JSON over fetch
        ▼
app.py (Flask)
        ├─ POST /api/screen        → eligibility.py (deterministic) + explain.py (Claude)
        └─ POST /api/form/<program> → forms.py (pypdf fills the fillable PDF)
```

| File | Role |
| --- | --- |
| `profile.py` | `Profile` Pydantic model — the single shared intake object (5 core + 10 flag fields) and income/asset band → number helpers. |
| `eligibility.py` | Deterministic `screen_snap/medicaid/tanf/eitc` + `screen_all` aggregator. FPL table + benefit constants at top **with public-source citations**. Math only — no Claude. Biases toward fewer false negatives. |
| `explain.py` | Claude via `messages.parse()`, `MODEL = "claude-opus-4-8"`. `normalize_notes()` maps free-text → flags; `explain_results()` writes plain-language copy + document checklists. Refusals → `RefusalError`. |
| `generate_forms.py` | Builds the four fillable PDFs + `.fields.json` maps (reportlab AcroForm text fields). Run once to (re)create `forms/`. |
| `forms.py` | `fill_form(program, profile)` — resolves the field map and fills the PDF via pypdf, returns bytes. |
| `app.py` | Flask routes; keeps the API key server-side; `RefusalError`→422, `anthropic.APIError`→502, missing key→500. |
| `templates/`, `static/` | Stepper (number picker + income slider + chips), ranked results with "people often miss this" tags, review-and-confirm with documents checklist + filled-PDF download. |

## Key conventions (preserve in any change)

- **Eligibility is deterministic.** Thresholds and benefit estimates live in
  `eligibility.py` with cited, dated constants. Claude never computes or guesses them.
  Update a yearly threshold there only.
- **One profile, many forms.** `Profile` is the single source of truth. Adding a program
  = one `screen_*` function + one fillable PDF + one `.fields.json` map. Never re-ask data
  already in the profile. The form's identity fields (name, SSN, signature) are left
  **blank on purpose** — see below.
- **Assisted submission, never autonomous.** Nothing is transmitted to a government
  portal. The filled PDF leaves identity/signature fields blank; the "confirm" step only
  marks the prepared packet ready. Keep this guardrail in the schemas, prompts, and UI.
- **Never decide or promise.** Results say "likely qualify" / "worth applying", never
  "approved" or "you will get". The agency decides; the tool prepares.
- **Bias to fewer false negatives.** Near-threshold cases return "maybe", and
  senior/disability/high-housing rules nudge verdicts upward. Don't tighten this without
  reason.
- **Field-map keys are shared.** `forms/<program>.fields.json` keys must match the logical
  keys resolved in `forms.py:_resolve`, and the income/asset band labels in
  `static/app.js` must match the keys in `profile.py`. Keep them in sync.

## Run / verify

```bash
pip install -r requirements.txt
python eligibility.py          # smoke-test the rules (no API key needed)
python generate_forms.py       # (re)build forms/*.pdf + *.fields.json
python forms.py                # fill all 4 PDFs from a sample profile (no API key)
cp .env.example .env           # add your ANTHROPIC_API_KEY
python app.py                  # serves http://localhost:5000
```

`python eligibility.py` prints ranked verdicts for a sample single-parent household.
The `/api/screen` path needs a real key; the form-fill path does not.
