"""Build docs/data.json for the demo page from the pipeline's outputs.

Reads data/results.json, data/seed_interview.json and data/agent_runs.json.
Names stay as initials and NPIs stay masked, as results.json already has them.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text())


def scrubber(raw):
    """Swap every last and middle name in free text for an initial, and mask license numbers.

    First names stay, since a nickname call can't be read without them.
    """
    names = set()
    for part in (raw["sub"]["last"],) + ((raw["rec"]["middle"], raw["rec"]["last"]) if raw["rec"] else ()):
        for w in re.split(r"[\s-]+", part or ""):
            if len(w) > 1:
                names.add(w)
    licenses = sorted({t["license"] for t in (raw["rec"] or {}).get("taxonomies", []) if t.get("license")}
                      | {l for l in [(raw["rec"] or {}).get("leie", {}) and None] if l}, key=len, reverse=True)
    pat = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b",
                     re.I) if names else None

    def scrub(text):
        if not text:
            return text
        text = re.sub(r"\b\d{6}(\d{4})\b", "\u2022\u2022\u2022\u2022\u2022\u2022\\1", text)
        for lic in licenses:
            if len(lic) >= 3:
                text = re.sub(re.escape(lic), "\u2022\u2022\u2022", text, flags=re.I)
        text = re.sub(r"#\s?[A-Z0-9-]{4,}", "#\u2022\u2022\u2022", text)
        text = re.sub(r"(?<![\d-])(?!(?:19|20)\d{2}-\d{2}-\d{2})\d[\d-]{4,}\d(?![\d-])", "\u2022\u2022\u2022", text)
        return pat.sub(lambda m: m.group(0)[0].upper() + ".", text) if pat else text
    return scrub


def main():
    res = load("results.json")
    seed = load("seed_interview.json")
    runs = load("agent_runs.json")
    judged = len(runs["runs"])
    raw = {f["id"]: f for f in load("files.json")}
    files = []
    for f in res["files"]:
        scrub = scrubber(raw[f["id"]])
        files.append({
            "id": f["id"], "who": f["who"], "planted": f["planted"],
            "role": f["sub"]["role"], "state": f["sub"]["state"], "npi": f["sub"]["npi"],
            "reg": f["registry"], "oig": f["oig"], "o": f["outcomes"],
            "first_differs": f["sub"]["first_differs"], "last_differs": f["sub"]["last_differs"],
            "why": scrub(f["name_reason"]),
            "notes": [{k: scrub(v) if isinstance(v, str) else v for k, v in n.items()} for n in f["notes"]],
        })
    turns = []
    for t in seed["turns"]:
        turn = {"who": "agent" if t["who"] == "interviewer" else "coordinator", "text": t["text"]}
        if "map" in t:
            turn["map"] = t["map"]
        turns.append(turn)
    out = {
        "summary": res["summary"],
        "name_cases": res["name_cases"],
        "files": files,
        "interview": {"turns": turns, "map": seed["map"], "done": seed.get("done", False)},
        "cost": {"usd": round(runs.get("usd", 0), 2), "judged": judged, "runs_per_file": 3},
    }
    (ROOT / "docs" / "data.json").write_text(json.dumps(out, separators=(",", ":")))
    print(f"docs/data.json: {len(files)} files, {len(turns)} turns, {judged} judged")


if __name__ == "__main__":
    main()
