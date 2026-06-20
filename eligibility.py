"""Deterministic eligibility engine for BenefitBridge.

This module owns every number the user is allowed to trust: federal poverty
thresholds, program income limits, and estimated benefit values. Claude never
computes or guesses any of these (see explain.py for the language layer). Each
program is one `screen_*` function that returns a `ProgramResult`; `screen_all`
ranks them and tags the ones people commonly miss.

Design rule from the brief: BIAS TOWARD FEWER FALSE NEGATIVES. Where a deduction
or special rule (seniors, disability, high housing costs) would raise a limit, we
apply it, and when an applicant lands near a threshold we return "maybe" rather
than "unlikely" -- it is far worse to wrongly tell a qualifying person "no".

Thresholds are deterministic but change yearly and by state; every constant below
carries its public source and year so the UI can show the user what was used.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from profile import Profile

# --- Cited public constants ------------------------------------------------
# 2024 HHS Federal Poverty Guidelines, 48 contiguous states + DC. Annual dollars.
# Source: https://aspe.hhs.gov/poverty-guidelines (2024).
CRITERIA_YEAR = 2024
FPL_SOURCE = "2024 HHS Federal Poverty Guidelines (48 contiguous states + DC)"
FPL_BASE = 15060          # 1-person household, annual
FPL_PER_PERSON = 5380     # added per additional household member

# Program income limits as a percentage of the Federal Poverty Level.
SNAP_GROSS_LIMIT_PCT = 1.30        # 130% FPL gross (7 CFR 273.9). Seniors/disabled
SNAP_SENIOR_NET_NOTE = "net"        #   households test on NET income instead.
MEDICAID_EXPANSION_PCT = 1.38      # 138% FPL (ACA adult expansion). Source: CMS.
MEDICAID_PREGNANT_PCT = 2.13       # representative pregnancy/children pathway.
TANF_LIMIT_PCT = 0.50              # representative state cash-assistance ceiling.

# Estimated benefit values (representative; for the discovery screen only).
# SNAP FY2024 max monthly allotment by household size (48 states + DC).
# Source: USDA FNS COLA, https://www.fns.usda.gov/snap/allotment/COLA (FY2024).
SNAP_MAX_ALLOTMENT = {1: 291, 2: 535, 3: 766, 4: 973, 5: 1155,
                      6: 1386, 7: 1532, 8: 1751}
SNAP_EXTRA_PER_PERSON = 219        # each member beyond 8

# 2024 EITC maximum credit by number of qualifying children.
# Source: IRS Rev. Proc. 2023-34, https://www.irs.gov/credits-deductions/...eitc
EITC_MAX_CREDIT = {0: 632, 1: 4213, 2: 6960, 3: 7830}
# 2024 EITC AGI limits, by children, for non-joint filers (single/HoH).
EITC_AGI_LIMIT_SINGLE = {0: 18591, 1: 49084, 2: 55768, 3: 59899}
EITC_MARRIED_BONUS = 6500          # joint filers get a higher AGI ceiling.

# Representative average benefit values for cash/coverage programs.
TANF_AVG_MONTHLY = 492             # avg monthly TANF benefit (HHS ACF, ~2023).
MEDICAID_COVERAGE_VALUE = 7000     # approx annual per-enrollee value (CMS, ~2023).


Verdict = Literal["likely", "maybe", "unlikely"]


class ProgramResult(BaseModel):
    program: str                       # short key: "snap" | "medicaid" | "tanf" | "eitc"
    name: str                          # display name
    verdict: Verdict
    estimated_value: int               # dollars; period described in value_period
    value_period: Literal["monthly", "yearly", "one-time"]
    reasons: list[str]                 # deterministic, human-readable "why"
    commonly_missed: bool              # show the "people often miss this" tag
    criteria_note: str                 # the threshold + source used, for transparency


def fpl(household_size: int) -> int:
    """Annual Federal Poverty Level for a household of this size."""
    return FPL_BASE + FPL_PER_PERSON * (household_size - 1)


def _band(income: float, limit: float) -> tuple[Verdict, float]:
    """Map income vs a limit to a verdict, with a 'maybe' cushion near the line.

    Within 10% above the limit -> 'maybe' (fewer false negatives). Returns the
    verdict and the ratio for use in reason text.
    """
    ratio = income / limit if limit else 0.0
    if income <= limit:
        return "likely", ratio
    if income <= limit * 1.10:
        return "maybe", ratio
    return "unlikely", ratio


def snap_max_allotment(household_size: int) -> int:
    if household_size <= 8:
        return SNAP_MAX_ALLOTMENT[household_size]
    return SNAP_MAX_ALLOTMENT[8] + SNAP_EXTRA_PER_PERSON * (household_size - 8)


# --- Per-program screens ---------------------------------------------------


def screen_snap(p: Profile) -> ProgramResult:
    annual = p.annual_income()
    limit = fpl(p.household_size) * SNAP_GROSS_LIMIT_PCT
    verdict, ratio = _band(annual, limit)
    reasons: list[str] = []

    if not p.is_citizen_or_qualified:
        verdict = "maybe"
        reasons.append(
            "SNAP has citizenship/qualified-noncitizen rules with many exceptions "
            "(children and some immigrants still qualify) -- worth checking, not a "
            "clear no."
        )

    monthly_limit = round(limit / 12)
    reasons.append(
        f"Household gross income is about ${round(p.monthly_income()):,}/mo vs the "
        f"SNAP gross limit of about ${monthly_limit:,}/mo "
        f"(130% of the poverty level for a household of {p.household_size})."
    )

    # Seniors/disabled test on NET income and get deductions -> nudge up.
    if (p.anyone_senior or p.anyone_disabled) and verdict == "unlikely":
        verdict = "maybe"
        reasons.append(
            "A household member is 60+ or has a disability, so SNAP uses NET income "
            "and extra deductions -- you may qualify even above the gross limit."
        )
    if p.high_housing_costs and verdict != "likely":
        reasons.append(
            "High housing/utility costs can be deducted, which often lowers countable "
            "income below the limit."
        )
    if p.pays_dependent_care and verdict != "likely":
        reasons.append(
            "Dependent-care costs paid so you can work are deductible and may lower "
            "your countable income."
        )

    return ProgramResult(
        program="snap",
        name="SNAP (food assistance)",
        verdict=verdict,
        estimated_value=snap_max_allotment(p.household_size),
        value_period="monthly",
        reasons=reasons,
        commonly_missed=p.anyone_senior,  # senior SNAP is badly under-claimed
        criteria_note=f"SNAP gross income limit = 130% FPL. {FPL_SOURCE}.",
    )


def screen_medicaid(p: Profile) -> ProgramResult:
    annual = p.annual_income()
    pct = MEDICAID_PREGNANT_PCT if (p.anyone_pregnant or p.children_under_19) \
        else MEDICAID_EXPANSION_PCT
    limit = fpl(p.household_size) * pct
    verdict, ratio = _band(annual, limit)
    reasons: list[str] = []

    if not p.is_citizen_or_qualified:
        verdict = "maybe"
        reasons.append(
            "Medicaid has immigration rules, but pregnant people and children often "
            "qualify regardless, and emergency Medicaid is broader -- check, don't "
            "assume no."
        )

    pct_label = int(pct * 100)
    reasons.append(
        f"Household income is about {round(ratio * pct_label)}% of the poverty level; "
        f"this Medicaid pathway covers up to {pct_label}%."
    )
    if p.anyone_pregnant:
        reasons.append("A pregnancy pathway applies, which uses a higher income limit.")
    if p.children_under_19:
        reasons.append(
            "Children usually qualify at higher income limits than adults (CHIP/"
            "Medicaid), even if the adults do not."
        )
    if p.anyone_senior or p.anyone_disabled:
        reasons.append(
            "Age 60+ or a disability opens additional Medicaid pathways beyond the "
            "income test shown here."
        )

    return ProgramResult(
        program="medicaid",
        name="Medicaid (health coverage)",
        verdict=verdict,
        estimated_value=MEDICAID_COVERAGE_VALUE,
        value_period="yearly",
        reasons=reasons,
        commonly_missed=False,
        criteria_note=(
            f"Medicaid limit = {pct_label}% FPL (adult expansion / pregnancy-children "
            f"pathway). {FPL_SOURCE}."
        ),
    )


def screen_tanf(p: Profile) -> ProgramResult:
    annual = p.annual_income()
    limit = fpl(p.household_size) * TANF_LIMIT_PCT
    verdict, ratio = _band(annual, limit)
    reasons: list[str] = []

    # TANF is for families with children (or a pregnancy). No kids -> usually no.
    if p.children_under_19 == 0 and not p.anyone_pregnant:
        verdict = "unlikely"
        reasons.append(
            "TANF cash assistance is for families with children (or a pregnancy); "
            "no dependent children were entered."
        )
    else:
        reasons.append(
            f"Income is about {round(ratio * 100)}% of a representative TANF ceiling "
            f"(~50% of the poverty level). State limits vary widely."
        )
        if not p.is_citizen_or_qualified:
            verdict = "maybe"
            reasons.append("TANF has immigration rules with exceptions -- worth checking.")
        if p.assets() > 2500 and verdict == "likely":
            verdict = "maybe"
            reasons.append(
                "Some states apply an asset test (often ~$2,500); your savings may be "
                "near that line."
            )

    return ProgramResult(
        program="tanf",
        name="TANF (cash assistance)",
        verdict=verdict,
        estimated_value=TANF_AVG_MONTHLY,
        value_period="monthly",
        reasons=reasons,
        commonly_missed=False,
        criteria_note=(
            "TANF limits and benefits are set by each state; ~50% FPL is a "
            "representative ceiling used for screening."
        ),
    )


def screen_eitc(p: Profile) -> ProgramResult:
    kids = min(p.children_under_19, 3)         # EITC tables cap at 3+
    annual = p.annual_income()
    base_limit = EITC_AGI_LIMIT_SINGLE[kids]
    limit = base_limit + (EITC_MARRIED_BONUS if p.filing_status == "married_jointly"
                          else 0)
    reasons: list[str] = []

    if not p.has_earned_income:
        return ProgramResult(
            program="eitc",
            name="EITC (Earned Income Tax Credit)",
            verdict="unlikely",
            estimated_value=EITC_MAX_CREDIT[kids],
            value_period="one-time",
            reasons=["The EITC requires income earned from a job or self-employment, "
                     "and none was entered."],
            commonly_missed=True,
            criteria_note=f"EITC requires earned income. IRS, tax year {CRITERIA_YEAR}.",
        )
    if not p.has_valid_ssn:
        return ProgramResult(
            program="eitc",
            name="EITC (Earned Income Tax Credit)",
            verdict="maybe",
            estimated_value=EITC_MAX_CREDIT[kids],
            value_period="one-time",
            reasons=["The EITC needs an SSN valid for work for you (and spouse/"
                     "children). Confirm the SSN status."],
            commonly_missed=True,
            criteria_note=f"EITC requires a work-valid SSN. IRS, tax year {CRITERIA_YEAR}.",
        )

    verdict, ratio = _band(annual, limit)
    reasons.append(
        f"Earned income of about ${round(annual):,}/yr vs the EITC limit of "
        f"${limit:,} for {kids} qualifying child(ren) "
        f"({'married filing jointly' if p.filing_status == 'married_jointly' else 'your filing status'})."
    )
    reasons.append(
        "EITC is one of the most-missed credits -- nearly 1 in 5 eligible workers "
        "never claim it."
    )

    return ProgramResult(
        program="eitc",
        name="EITC (Earned Income Tax Credit)",
        verdict=verdict,
        estimated_value=EITC_MAX_CREDIT[kids],
        value_period="one-time",
        reasons=reasons,
        commonly_missed=True,             # the headline "didn't know about this"
        criteria_note=(
            f"EITC AGI limit = ${limit:,} for {kids} child(ren). "
            f"IRS Rev. Proc. 2023-34, tax year {CRITERIA_YEAR}."
        ),
    )


# --- Aggregator ------------------------------------------------------------

_VERDICT_RANK = {"likely": 0, "maybe": 1, "unlikely": 2}


def screen_all(p: Profile) -> list[ProgramResult]:
    """Screen every program and rank for the discovery screen.

    Ordering: best verdict first, then highest annualized estimated value, so the
    strongest, most valuable matches surface at the top.
    """
    results = [screen_snap(p), screen_medicaid(p), screen_tanf(p), screen_eitc(p)]

    def annualized(r: ProgramResult) -> int:
        if r.value_period == "monthly":
            return r.estimated_value * 12
        return r.estimated_value

    results.sort(key=lambda r: (_VERDICT_RANK[r.verdict], -annualized(r)))
    return results


# --- Standalone smoke test (no API key needed) -----------------------------

if __name__ == "__main__":
    # A working single parent of two, part-time wages, high rent.
    sample = Profile(
        household_size=3,
        income_band="$2,001 – $3,000",
        income_period="monthly",
        state="CA",
        children_under_19=2,
        has_earned_income=True,
        filing_status="head_of_household",
        high_housing_costs=True,
    )
    print(f"Profile: household of {sample.household_size}, "
          f"~${round(sample.monthly_income()):,}/mo, {sample.children_under_19} kids\n")
    for r in screen_all(sample):
        val = f"${r.estimated_value:,}/{r.value_period}"
        print(f"  {r.verdict.upper():8} {r.name}  (est. {val})"
              f"{'  [commonly missed]' if r.commonly_missed else ''}")
        for reason in r.reasons:
            print(f"           - {reason}")
        print()
