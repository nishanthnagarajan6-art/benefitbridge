# BenefitBridge

**Enter your situation once. See every assistance program you likely qualify for.
Get your applications auto-filled and ready to review and submit.**

Billions in assistance go unclaimed every year — not because people are ineligible,
but because they don't know programs exist, don't realize they qualify, or stall on
complex paperwork. BenefitBridge fixes that awareness + paperwork friction with one
short, plain-language flow.

## How it works

1. **Guided intake** — a mobile-first stepper asks ~15 simple questions using number
   pickers, an income slider, and tap-to-select chips. No exact figures required.
2. **Eligibility screen** — a deterministic rules engine checks the profile against
   **SNAP, Medicaid, TANF, and EITC** and returns *likely / maybe / less likely*, with
   an estimated value and the exact reasons.
3. **Discovery** — ranked results, with a "people often miss this" tag on the
   commonly-missed programs (EITC, senior SNAP).
4. **Auto-fill** — the single profile fills each program's official application PDF.
   Your name, SSN, and signature are left blank for you to complete.
5. **Review & confirm** — a clean summary with a documents checklist and the filled
   PDF to download. Nothing is submitted automatically — you review and submit.

## Design principles

- **Eligibility is deterministic.** Thresholds and benefit estimates are computed in
  code from cited, dated public sources — the model never guesses them.
- **Claude does the language, not the math.** It guides the intake, normalizes any
  free-text, and writes the plain-language explanations and checklists.
- **Assisted, not autonomous.** The tool prepares applications and walks you to the
  submit step. The agency makes the final decision.
- **Fewer false negatives.** Near-threshold and senior/disability cases lean toward
  "maybe", so no one is wrongly told "you don't qualify".

## Run

```bash
pip install -r requirements.txt
cp .env.example .env            # add your ANTHROPIC_API_KEY
python generate_forms.py        # build the fillable PDFs (first run only)
python app.py                   # http://localhost:5000
```

No-API-key checks:

```bash
python eligibility.py           # ranked verdicts for a sample household
python forms.py                 # fill all 4 PDFs from a sample profile
```

## Disclaimer

BenefitBridge is a screening and preparation aid. It does **not** determine eligibility
and does **not** submit applications. Eligibility rules change yearly and by state;
always confirm with your state agency. Estimated values are representative, not promises.
