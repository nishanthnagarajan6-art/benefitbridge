"""Build the four fillable application PDFs and their field maps.

Government application PDFs are often flat scans with no fillable AcroForm
fields, so pypdf can't fill them. Per the plan's fallback, we generate a clean,
fillable one-page facsimile of each program's application here -- so the
profile -> PDF pipeline (forms.py) always works for the demo. Each form has:

  * an ELIGIBILITY section we pre-fill from the single Profile (this is the
    ~70-80% of fields that are shared across programs), and
  * a "Complete before submitting" section (name, SSN, signature, ...) left
    blank on purpose -- reinforcing that submission is ASSISTED, not automated.

Run this once to (re)create forms/<program>.pdf + forms/<program>.fields.json.
All form fields are text fields (no checkboxes) so pypdf fills them reliably
across PDF viewers. Run: python generate_forms.py
"""

from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

FORMS_DIR = Path(__file__).parent / "forms"

# Logical value keys are resolved from the Profile in forms.py. The field map
# ties each PDF text-field name to one logical key; "" marks a blank field the
# applicant completes themselves.
#
# Each program lists rows of (label, pdf_field_name, logical_key).
ELIGIBILITY_FIELDS = {
    "snap": [
        ("Household size", "snap_household_size", "household_size"),
        ("Monthly household income", "snap_income", "monthly_income"),
        ("State", "snap_state", "state"),
        ("Children under 19 in household", "snap_children", "children_under_19"),
        ("Member age 60+ or disabled", "snap_senior_disabled", "senior_or_disabled"),
        ("High housing/utility costs", "snap_housing", "high_housing_costs"),
        ("Pays dependent care to work", "snap_depcare", "pays_dependent_care"),
        ("U.S. citizen / qualified noncitizen", "snap_citizen", "citizen"),
    ],
    "medicaid": [
        ("Household size", "med_household_size", "household_size"),
        ("Annual household income", "med_income", "annual_income"),
        ("State", "med_state", "state"),
        ("Children under 19 in household", "med_children", "children_under_19"),
        ("Anyone pregnant", "med_pregnant", "pregnant"),
        ("Member age 60+ or disabled", "med_senior_disabled", "senior_or_disabled"),
        ("U.S. citizen / qualified noncitizen", "med_citizen", "citizen"),
    ],
    "tanf": [
        ("Household size", "tanf_household_size", "household_size"),
        ("Monthly household income", "tanf_income", "monthly_income"),
        ("State", "tanf_state", "state"),
        ("Children under 19 in household", "tanf_children", "children_under_19"),
        ("Anyone pregnant", "tanf_pregnant", "pregnant"),
        ("Savings / cash on hand", "tanf_assets", "assets"),
        ("U.S. citizen / qualified noncitizen", "tanf_citizen", "citizen"),
    ],
    "eitc": [
        ("Filing status", "eitc_filing", "filing_status"),
        ("Annual earned income", "eitc_income", "annual_income"),
        ("Qualifying children", "eitc_children", "children_under_19"),
        ("Has earned income", "eitc_earned", "has_earned_income"),
        ("Valid SSN for work", "eitc_ssn", "valid_ssn"),
        ("State", "eitc_state", "state"),
    ],
}

# Identity fields every form leaves blank for the applicant to complete.
COMPLETE_LATER = [
    ("Full legal name", "applicant_name"),
    ("Home address", "applicant_address"),
    ("Social Security Number", "applicant_ssn"),
    ("Phone number", "applicant_phone"),
    ("Signature", "applicant_signature"),
    ("Date", "applicant_date"),
]

FORM_TITLES = {
    "snap": "SNAP (Food Assistance) Application",
    "medicaid": "Medicaid Health Coverage Application",
    "tanf": "TANF Cash Assistance Application",
    "eitc": "Earned Income Tax Credit (EITC) Worksheet",
}


def _draw_section(c, title, y):
    c.setFont("Helvetica-Bold", 12)
    c.setFillColorRGB(0.11, 0.44, 0.65)
    c.drawString(54, y, title)
    c.setFillColorRGB(0, 0, 0)
    c.line(54, y - 6, 558, y - 6)
    return y - 30


def _draw_field(c, label, field_name, y, prefill=True):
    """Draw a label and an AcroForm text field beneath/beside it."""
    c.setFont("Helvetica", 10)
    c.drawString(54, y + 4, f"{label}:")
    c.acroForm.textfield(
        name=field_name,
        x=270, y=y - 4, width=288, height=20,
        borderStyle="underlined",
        borderColor=None if prefill else None,
        fillColor=None,
        forceBorder=True,
        fontSize=10,
        value="",
    )
    return y - 32


def build_form(program: str) -> None:
    pdf_path = FORMS_DIR / f"{program}.pdf"
    map_path = FORMS_DIR / f"{program}.fields.json"

    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 16)
    c.drawString(54, height - 60, FORM_TITLES[program])
    c.setFont("Helvetica-Oblique", 9)
    c.setFillColorRGB(0.36, 0.42, 0.48)
    c.drawString(54, height - 78,
                 "Prepared by BenefitBridge from your profile. Review every field, "
                 "then complete and sign before submitting.")
    c.setFillColorRGB(0, 0, 0)

    y = height - 120
    y = _draw_section(c, "Your eligibility information (pre-filled)", y)
    field_map: dict[str, str] = {}
    for label, field_name, logical_key in ELIGIBILITY_FIELDS[program]:
        y = _draw_field(c, label, field_name, y)
        field_map[field_name] = logical_key

    y -= 14
    y = _draw_section(c, "Complete before submitting", y)
    for label, field_name in COMPLETE_LATER:
        y = _draw_field(c, label, field_name, y, prefill=False)
        field_map[field_name] = ""  # blank -> applicant fills in

    # Footer disclaimer
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColorRGB(0.36, 0.42, 0.48)
    c.drawString(54, 50,
                 "This prepared application does not decide your eligibility and is "
                 "not submitted automatically. The agency makes the final decision.")
    c.save()

    map_path.write_text(json.dumps(field_map, indent=2), encoding="utf-8")
    print(f"  wrote {pdf_path.name} and {map_path.name} "
          f"({len(field_map)} fields)")


def main() -> None:
    FORMS_DIR.mkdir(exist_ok=True)
    print("Building fillable forms + field maps:")
    for program in FORM_TITLES:
        build_form(program)
    print("Done.")


if __name__ == "__main__":
    main()
