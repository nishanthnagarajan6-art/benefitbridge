"""Claude language layer for BenefitBridge.

The deterministic engine (eligibility.py) decides verdicts and values; Claude
never touches those numbers. Claude does only the language work:

  1. normalize_notes() -- turn an optional free-text "anything else?" note into
     the structured profile flags (e.g. "I do gig work sometimes" -> earned
     income = yes). Edge-answer cleanup, not eligibility judgment.
  2. explain_results() -- turn each program's deterministic result into a warm,
     6th-grade-reading-level explanation plus a "documents you'll need" checklist.

Pattern mirrors the sibling projects: messages.parse() with a Pydantic
output_format, MODEL = claude-opus-4-8, explicit refusal handling.
"""

from __future__ import annotations

import json

import anthropic
from pydantic import BaseModel

from eligibility import ProgramResult
from profile import Profile

MODEL = "claude-opus-4-8"
MAX_TOKENS = 4000


class RefusalError(RuntimeError):
    """Raised when the model declines to process the request."""


# --- 1. Free-text note normalization ---------------------------------------


class FlagOverrides(BaseModel):
    """Flags Claude inferred from the user's free-text note. Only set a field
    when the note clearly implies it; otherwise leave it None to keep the
    user's original answer."""
    has_earned_income: bool | None = None
    anyone_pregnant: bool | None = None
    anyone_senior: bool | None = None
    anyone_disabled: bool | None = None
    high_housing_costs: bool | None = None
    pays_dependent_care: bool | None = None
    note_summary: str = ""             # one short sentence of what was understood


NORMALIZE_SYSTEM = """\
You help structure a benefits applicant's free-text note into a few yes/no flags \
so they don't have to re-answer questions. You ONLY map plain statements to flags. \
You never decide eligibility, never invent facts, and never override a flag the \
note doesn't clearly support -- leave those as null. Be conservative: when in \
doubt, null.\
"""


def normalize_notes(p: Profile) -> FlagOverrides:
    """Infer profile flags from p.notes. Returns empty overrides if no notes."""
    if not p.notes.strip():
        return FlagOverrides()

    client = anthropic.Anthropic()
    response = client.messages.parse(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=NORMALIZE_SYSTEM,
        messages=[{
            "role": "user",
            "content": (
                "Here is what the applicant added in their own words. Map only what "
                "it clearly implies to the flags; leave anything uncertain as null.\n\n"
                f"Note: \"{p.notes.strip()}\""
            ),
        }],
        output_format=FlagOverrides,
    )
    if response.stop_reason == "refusal":
        raise RefusalError("The assistant declined to read this note.")
    return response.parsed_output


def apply_overrides(p: Profile, overrides: FlagOverrides) -> Profile:
    """Return a copy of the profile with any non-null overrides applied."""
    updates = {k: v for k, v in overrides.model_dump().items()
               if k != "note_summary" and v is not None}
    return p.model_copy(update=updates) if updates else p


# --- 2. Plain-language result explanations ---------------------------------


class ProgramExplanation(BaseModel):
    program: str                       # echo the program key
    friendly_explanation: str          # 2-3 plain sentences for this household
    documents_needed: list[str]        # what to gather before submitting


class ResultsExplanation(BaseModel):
    intro: str                         # one warm sentence framing the results
    programs: list[ProgramExplanation]


EXPLAIN_SYSTEM = """\
You are a kind, plain-spoken benefits navigator talking to one person who may be \
stressed and short on time. You are given DETERMINISTIC screening results that are \
already decided -- a verdict (likely / maybe / unlikely), an estimated value, and \
the exact reasons. Your job is ONLY to put those into warm, clear language and to \
list the documents the person should gather.

Rules:
1. NEVER change, soften, or contradict the given verdict or value. Restate them \
   faithfully. You are explaining, not deciding.
2. NEVER promise approval. Say things like "you likely qualify" or "it's worth \
   applying", never "you are approved" or "you will get".
3. Write at about a 6th-grade reading level. Short sentences. No jargon.
4. For documents_needed, list the realistic paperwork for THAT program (e.g. pay \
   stubs, ID, proof of address, Social Security numbers, last tax return for EITC). \
   Keep each item short.
5. For an "unlikely" program, be gentle and brief, and note if a small change \
   (like a senior/disability rule) could matter.\
"""


def explain_results(p: Profile, results: list[ProgramResult]) -> ResultsExplanation:
    """Generate friendly explanations + document checklists for each result."""
    client = anthropic.Anthropic()

    payload = {
        "household": {
            "size": p.household_size,
            "monthly_income": round(p.monthly_income()),
            "state": p.state,
            "children_under_19": p.children_under_19,
        },
        "results": [
            {
                "program": r.program,
                "name": r.name,
                "verdict": r.verdict,
                "estimated_value": r.estimated_value,
                "value_period": r.value_period,
                "reasons": r.reasons,
            }
            for r in results
        ],
    }

    response = client.messages.parse(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=EXPLAIN_SYSTEM,
        messages=[{
            "role": "user",
            "content": (
                "Here are this household's screening results. For each program, write "
                "a friendly explanation that faithfully restates the verdict and value, "
                "and list the documents they should gather. Keep the same program keys."
                "\n\n" + json.dumps(payload, indent=2)
            ),
        }],
        output_format=ResultsExplanation,
    )
    if response.stop_reason == "refusal":
        raise RefusalError("The assistant declined to explain these results.")
    return response.parsed_output
