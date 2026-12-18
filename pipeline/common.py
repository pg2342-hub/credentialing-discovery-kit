"""Shared constants and the decision rule the agent applies to a process map."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MODEL = "claude-opus-5-5"

# Nurse Licensure Compact. Only states whose status is clear on the NCSBN map
# (nursecompact.com/files/NLC_Map.pdf, read 2026-12-18) are used in this build.
NLC_MEMBERS = {"AZ", "CO", "FL", "GA", "NC", "OH", "TN", "TX", "VA"}
NLC_NON_MEMBERS = {"CA", "IL", "MN", "NV", "NY", "OR"}

RANK = {"clear": 0, "hold": 1, "reject": 2}
CHECKS = ["npi_format", "npi_in_registry", "name_match", "role_match",
          "license_in_assignment_state", "oig_exclusion"]


def role_for_taxonomy(code: str) -> str | None:
    """Provider type for an NPPES taxonomy code (only the four roles in scope)."""
    if code.startswith("163W"):
        return "RN"
    if code in ("164W00000X", "164X00000X"):
        return "LPN"
    if code.startswith("363L"):
        return "NP"
    if code.startswith("363A"):
        return "PA"
    return None


def npi_check_digit_ok(npi: str) -> bool:
    """NPI check digit: Luhn over '80840' + the first nine digits."""
    if len(npi) != 10 or not npi.isdigit():
        return False
    digits = [int(c) for c in "80840" + npi[:9]]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - total % 10) % 10 == int(npi[9])


def decide(outcomes: dict, cmap: dict) -> dict:
    """Apply a process map to one file's check outcomes.

    outcomes[check] is one of: pass, fail, unclear, compact, skipped.
    A failed check takes its on_fail action. An unclear result is always held.
    'compact' (licensed in a compact state, not the assignment state) is held for a
    multistate check when accept_compact is true, otherwise treated as a failure.
    Reject beats hold beats clear.
    """
    checks = cmap["checks"]
    reasons = []
    verdict = "clear"
    for name in CHECKS:
        c = checks[name]
        if not c["use"]:
            continue
        o = outcomes.get(name, "skipped")
        action = None
        if o == "fail":
            action = c["on_fail"]
        elif o == "unclear":
            action = "hold"
        elif o == "compact":
            action = "hold" if c.get("accept_compact") else c["on_fail"]
        if action:
            reasons.append({"check": name, "action": action, "outcome": o})
            if RANK[action] > RANK[verdict]:
                verdict = action
    return {"verdict": verdict, "reasons": reasons}


def load(name):
    return json.loads((DATA / name).read_text())


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
