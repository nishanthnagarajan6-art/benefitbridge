"""The single shared intake object for BenefitBridge.

A user answers a short, plain-language stepper once. Every answer lands in one
`Profile`, and every program's eligibility rule (eligibility.py) and every
application form (forms.py) reads from this same object -- so the user never
enters the same fact twice. ~5 core fields drive all four programs; the rest are
program-specific flags that mostly *raise* limits (senior/disabled rules, SNAP
deductions), which is how we bias toward fewer false negatives.

Income is collected as a RANGE on a slider, not an exact number (mRelief's
finding: people answer ranges more accurately). We screen against the midpoint of
the chosen range, deterministically, in eligibility.py.
"""

from typing import Literal

from pydantic import BaseModel, Field

# Income slider buckets. The user drags to a range; we screen on its midpoint.
# Open-ended top bucket uses a representative midpoint. Values are dollars.
INCOME_BANDS: dict[str, tuple[int, int]] = {
    "$0": (0, 0),
    "$1 – $1,000": (1, 1000),
    "$1,001 – $2,000": (1001, 2000),
    "$2,001 – $3,000": (2001, 3000),
    "$3,001 – $4,000": (3001, 4000),
    "$4,001 – $5,000": (4001, 5000),
    "$5,001 – $7,500": (5001, 7500),
    "$7,500+": (7500, 10000),
}

# Asset slider buckets (cash/savings/bank). Used by SNAP (some states) and TANF.
ASSET_BANDS: dict[str, tuple[int, int]] = {
    "Less than $1,000": (0, 1000),
    "$1,000 – $2,500": (1000, 2500),
    "$2,500 – $5,000": (2500, 5000),
    "More than $5,000": (5000, 10000),
}

FilingStatus = Literal["single", "married_jointly", "head_of_household", "not_filing"]


class Profile(BaseModel):
    """One household's situation -- the input to every program screen and form."""

    # --- Core (all four programs read these) ---
    household_size: int = Field(ge=1, le=12)
    income_band: str                       # a key of INCOME_BANDS
    income_period: Literal["monthly", "yearly"]
    state: str                             # two-letter USPS code, e.g. "CA"
    children_under_19: int = Field(ge=0, le=10)

    # --- Flags (program-specific) ---
    has_earned_income: bool = False        # EITC
    filing_status: FilingStatus = "not_filing"  # EITC
    has_valid_ssn: bool = True             # EITC (valid for work)
    anyone_pregnant: bool = False          # Medicaid, TANF
    anyone_senior: bool = False            # SNAP, Medicaid (age 60+)
    anyone_disabled: bool = False          # SNAP, Medicaid, TANF (incl. SSI/SSDI)
    is_citizen_or_qualified: bool = True    # SNAP, Medicaid, TANF
    asset_band: str = "Less than $1,000"   # a key of ASSET_BANDS (SNAP, TANF)
    pays_dependent_care: bool = False      # SNAP deduction
    high_housing_costs: bool = False       # SNAP deduction (raises income limit)

    # Optional free-text the user can add; explain.py (Claude) may normalize it
    # into the flags above. Never required.
    notes: str = ""

    # --- Derived helpers (deterministic; no model guessing) ---

    def monthly_income(self) -> float:
        """Midpoint of the chosen income band, expressed as a MONTHLY figure."""
        low, high = INCOME_BANDS.get(self.income_band, (0, 0))
        midpoint = (low + high) / 2
        return midpoint / 12 if self.income_period == "yearly" else midpoint

    def annual_income(self) -> float:
        """Midpoint of the chosen income band, expressed as an ANNUAL figure."""
        return self.monthly_income() * 12

    def assets(self) -> float:
        """Midpoint of the chosen asset band, in dollars."""
        low, high = ASSET_BANDS.get(self.asset_band, (0, 0))
        return (low + high) / 2
