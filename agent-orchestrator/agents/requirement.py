"""Requirement Agent: parses the user's requirement, classifies the scenario,
and detects ambiguity that must be clarified before any code is written."""
import re
from . import llm

# Ambiguity rules: (pattern, missing-info question). A requirement matching a
# rule WITHOUT supplying the missing value is ambiguous.
AMBIGUITY_RULES = [
    (re.compile(r"\bexpir(e|ation|es)\b", re.I),
     "What should the default expiration period be (e.g. 7, 30, 90 days)? "
     "Should users be allowed to customise it per URL?"),
    (re.compile(r"\banalytics\b", re.I),
     "Which analytics matter: click counts only, or also timestamps, referrer and user-agent breakdowns?"),
    (re.compile(r"\bauth(entication|orisation|orization)?\b", re.I),
     "Which auth mechanism: API keys, username/password, or OAuth2? Who may call the protected endpoints?"),
]

SCENARIO_HINTS = [
    (re.compile(r"\bbuild\b.*\burl shortener\b", re.I), "greenfield"),
    (re.compile(r"\badd\b.*\bexpir", re.I), "brownfield"),
    (re.compile(r"\bexpir", re.I), "brownfield"),
]

def run(ctx: dict) -> dict:
    requirement = ctx["requirement"]
    lowered = requirement.lower()
    scenario = "brownfield"
    for pat, name in SCENARIO_HINTS:
        if pat.search(requirement):
            scenario = name
            break
    if ctx.get("scenario"):
        scenario = ctx["scenario"]

    questions = []
    assumptions = []
    for pat, question in AMBIGUITY_RULES:
        if pat.search(requirement):
            # Consider it answered only if the requirement states a concrete value.
            if "expir" in pat.pattern and re.search(r"\b\d+\s*(day|week|month|hour)s?\b", lowered):
                continue
            # "Add/implement expiration support" is a concrete feature request:
            # proceed with a documented default (30 days, configurable) instead
            # of blocking. Only a bare "URLs should automatically expire" with
            # no scope at all is treated as ambiguous.
            if "expir" in pat.pattern and re.search(r"\b(add|implement|support|enable)\b.{0,40}\bexpir", lowered):
                assumptions.append("Default expiration 30 days assumed (configurable via app.url.default-expiry-days); users may supply expiresAt per URL.")
                continue
            if "analytics" in pat.pattern and re.search(r"\b(click analytics|click count|clicks|referr|user-agent|timestamp)", lowered):
                continue
            if "auth" in pat.pattern and re.search(r"\b(api key|oauth|jwt|password)\b", lowered):
                continue
            questions.append(question)

    llm_note = llm.generate(
        f"Requirement: {requirement}\nSummarise the intent in one sentence and list any missing information.",
        system="You are a requirements analyst. Be concise.")
    return {
        "agent": "requirement",
        "scenario": scenario,
        "intent": f"{scenario.title()} change: {requirement.strip()}",
        "ambiguous": bool(questions),
        "clarification_questions": questions,
        "assumptions": assumptions,
        "llm_note": llm_note,
    }
