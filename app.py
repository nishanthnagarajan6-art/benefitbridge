"""Flask app for BenefitBridge.

Serves the guided intake UI and three JSON/PDF endpoints. Keeps the Anthropic API
key server-side. The eligibility math is deterministic (eligibility.py); Claude
(explain.py) only adds plain-language copy; forms.py fills the application PDFs.

Routes:
  GET  /                     -> the single-page stepper UI
  POST /api/screen           -> validate profile, run engine + Claude, return JSON
  POST /api/form/<program>   -> stream the filled application PDF for download
"""

import os

import anthropic
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file
from pydantic import ValidationError
import io

from eligibility import screen_all
from explain import RefusalError, apply_overrides, explain_results, normalize_notes
from forms import PROGRAMS, fill_form
from profile import Profile

load_dotenv()  # pull ANTHROPIC_API_KEY out of a local .env file if present

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024  # tiny JSON payloads only


def _require_key():
    """Return an error response tuple if the API key is missing, else None."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return (
            jsonify(error="Server is missing its ANTHROPIC_API_KEY. Set it in .env."),
            500,
        )
    return None


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/screen")
def screen():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Please send your answers as JSON."), 400

    try:
        profile = Profile(**data)
    except ValidationError as exc:
        return jsonify(error="Some answers were missing or invalid.",
                       detail=exc.errors()), 400

    key_error = _require_key()
    if key_error:
        return key_error

    try:
        # Claude normalizes any free-text note into flags before screening.
        profile = apply_overrides(profile, normalize_notes(profile))
        results = screen_all(profile)                 # deterministic
        explanation = explain_results(profile, results)  # Claude copy
    except RefusalError as exc:
        return jsonify(error=str(exc)), 422
    except anthropic.APIError as exc:
        app.logger.exception("Anthropic API error")
        return jsonify(error=f"The assistant had trouble: {exc}"), 502

    # Merge deterministic results with Claude's friendly copy, keyed by program.
    copy_by_program = {e.program: e for e in explanation.programs}
    merged = []
    for r in results:
        e = copy_by_program.get(r.program)
        merged.append({
            **r.model_dump(),
            "friendly_explanation": e.friendly_explanation if e else "",
            "documents_needed": e.documents_needed if e else [],
        })

    return jsonify(intro=explanation.intro, programs=merged)


@app.post("/api/form/<program>")
def form(program):
    if program not in PROGRAMS:
        return jsonify(error="Unknown program."), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Please send your answers as JSON."), 400

    try:
        profile = Profile(**data)
    except ValidationError:
        return jsonify(error="Some answers were missing or invalid."), 400

    try:
        pdf_bytes = fill_form(program, profile)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"benefitbridge-{program}-application.pdf",
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
