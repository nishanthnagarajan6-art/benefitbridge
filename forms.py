"""Fill a program's application PDF from the single Profile.

This is the "one profile, many forms" payoff: every value comes from the same
`Profile`, mapped onto each program's fillable PDF by its `forms/<program>.fields.json`
map. The map ties a PDF text-field name to a logical key; `_resolve` turns that
key into the display string. A blank key ("") is left for the applicant to fill
in themselves (name, SSN, signature) -- submission is assisted, not automated.

`fill_form` returns PDF bytes; app.py streams them as a download. No Claude here:
the form only reflects what the user already entered.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from profile import Profile

FORMS_DIR = Path(__file__).parent / "forms"
PROGRAMS = {"snap", "medicaid", "tanf", "eitc"}

_FILING_LABELS = {
    "single": "Single",
    "married_jointly": "Married filing jointly",
    "head_of_household": "Head of household",
    "not_filing": "Not filing",
}


def _yes_no(flag: bool) -> str:
    return "Yes" if flag else "No"


def _resolve(key: str, p: Profile) -> str:
    """Turn a logical field-map key into the string written onto the form."""
    if key == "":
        return ""                                  # applicant completes this
    if key == "household_size":
        return str(p.household_size)
    if key == "children_under_19":
        return str(p.children_under_19)
    if key == "state":
        return p.state
    if key == "monthly_income":
        return f"${round(p.monthly_income()):,} / month"
    if key == "annual_income":
        return f"${round(p.annual_income()):,} / year"
    if key == "assets":
        return p.asset_band
    if key == "filing_status":
        return _FILING_LABELS.get(p.filing_status, p.filing_status)
    if key == "senior_or_disabled":
        return _yes_no(p.anyone_senior or p.anyone_disabled)
    if key == "high_housing_costs":
        return _yes_no(p.high_housing_costs)
    if key == "pays_dependent_care":
        return _yes_no(p.pays_dependent_care)
    if key == "pregnant":
        return _yes_no(p.anyone_pregnant)
    if key == "citizen":
        return _yes_no(p.is_citizen_or_qualified)
    if key == "has_earned_income":
        return _yes_no(p.has_earned_income)
    if key == "valid_ssn":
        return _yes_no(p.has_valid_ssn)
    raise KeyError(f"Unknown field-map key: {key!r}")


def fill_form(program: str, p: Profile) -> bytes:
    """Fill `forms/<program>.pdf` from the profile and return the PDF bytes.

    Raises ValueError for an unknown program or a missing form/map file.
    """
    if program not in PROGRAMS:
        raise ValueError(f"Unknown program: {program!r}")

    pdf_path = FORMS_DIR / f"{program}.pdf"
    map_path = FORMS_DIR / f"{program}.fields.json"
    if not pdf_path.exists() or not map_path.exists():
        raise ValueError(
            f"Missing form assets for {program!r}. Run: python generate_forms.py"
        )

    field_map: dict[str, str] = json.loads(map_path.read_text(encoding="utf-8"))
    values = {field: _resolve(key, p) for field, key in field_map.items()}

    reader = PdfReader(str(pdf_path))
    writer = PdfWriter()
    writer.append(reader)
    for page in writer.pages:
        writer.update_page_form_field_values(page, values)

    # NeedAppearances so viewers render the filled values immediately.
    writer.set_need_appearances_writer(True)

    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# --- Standalone smoke test (no API key needed) -----------------------------

if __name__ == "__main__":
    sample = Profile(
        household_size=3,
        income_band="$2,001 – $3,000",
        income_period="monthly",
        state="CA",
        children_under_19=2,
        has_earned_income=True,
        filing_status="head_of_household",
        anyone_senior=True,
        high_housing_costs=True,
    )
    out_dir = FORMS_DIR / "_filled_sample"
    out_dir.mkdir(exist_ok=True)
    for prog in sorted(PROGRAMS):
        data = fill_form(prog, sample)
        # Round-trip check: re-read and confirm a known field is populated.
        check = PdfReader(io.BytesIO(data))
        fields = check.get_fields() or {}
        filled = sum(1 for f in fields.values() if (f.get("/V") or "").strip())
        (out_dir / f"{prog}.pdf").write_bytes(data)
        print(f"  {prog:9} -> {len(data):>6} bytes, "
              f"{filled}/{len(fields)} fields populated")
    print(f"Sample filled PDFs written to {out_dir}")
