"""Merge code checks and the agent's judgment, apply the seed map, and score.

- Name judgment per file is the majority of three runs; agreement is reported.
- Expected verdicts come from the problem each file was given (planted) under the
  seed map, so they never come from the agent's own output.
Output: data/results.json, read by scripts/build_demo.py.
"""
from collections import Counter

from common import CHECKS, decide, load, save

NAME_TO_OUTCOME = {"yes": "pass", "unclear": "unclear", "no": "fail"}
EXPECTED_NAME = {"nickname": "pass", "new_last_name": "unclear"}


def initials(first, last):
    return f"{first[:1]}. {last[:1]}."


def main():
    files = load("files.json")
    runs = load("agent_runs.json")["runs"]
    seed = load("seed_interview.json")["map"]
    out, name_cases, agree3 = [], [], 0
    for f in files:
        o = dict(f["outcomes"])
        r = runs.get(f["id"], {})
        good = [v for v in r.values() if "error" not in v]
        name_votes = [v["name_judgment"]["same_person"] for v in good]
        if o["name_match"] == "judge":
            top, n = Counter(name_votes).most_common(1)[0] if name_votes else ("unclear", 0)
            o["name_match"] = NAME_TO_OUTCOME.get(top, "unclear")
            agree3 += n == len(name_votes) == 3
            name_cases.append({"id": f["id"], "planted": f["planted"], "votes": name_votes,
                               "got": o["name_match"], "expected": EXPECTED_NAME.get(f["planted"])})
        pick = good[0] if good else {"name_judgment": {"reason": ""}, "notes": []}
        rec = f["rec"]
        expected = dict(f["outcomes"])
        if expected["name_match"] == "judge":
            expected["name_match"] = EXPECTED_NAME.get(f["planted"], "unclear")
        out.append({
            "id": f["id"], "planted": f["planted"],
            "who": initials(f["sub"]["first"], f["sub"]["last"]),
            "sub": {"role": f["sub"]["role"], "state": f["sub"]["assignment_state"],
                    "npi": "\u2022\u2022\u2022\u2022\u2022\u2022" + f["sub"]["npi"][-4:],
                    "first_differs": rec is not None and f["sub"]["first"].lower() != rec["first"].lower(),
                    "last_differs": rec is not None and f["sub"]["last"].lower() != rec["last"].lower()},
            "registry": None if rec is None else {
                "credential": rec["credential"],
                "types": sorted({t["desc"] for t in rec["taxonomies"] if t["desc"]}),
                "states": sorted({t["state"] for t in rec["taxonomies"] if t["state"]}),
                "enumerated": rec["enumeration_date"][:4]},
            "oig": bool(rec and rec.get("leie")) or f["outcomes"]["oig_exclusion"] == "fail",
            "outcomes": o, "expected_outcomes": expected,
            "name_reason": pick["name_judgment"]["reason"] if f["outcomes"]["name_match"] == "judge" else "",
            "notes": pick["notes"],
            "seed": decide(o, seed),
            "seed_expected": decide(expected, seed),
        })
    right = sum(c["got"] == c["expected"] for c in name_cases if c["expected"])
    labeled = sum(1 for c in name_cases if c["expected"])
    verdicts = Counter(x["seed"]["verdict"] for x in out)
    match = sum(x["seed"]["verdict"] == x["seed_expected"]["verdict"] for x in out)
    by_check = Counter(r["check"] for x in out for r in x["seed"]["reasons"])
    summary = {
        "files": len(out), "verdicts": dict(verdicts), "verdict_matches_expected": match,
        "name_cases": len(name_cases), "name_right": right, "name_labeled": labeled,
        "name_all3_agree": agree3, "reasons_by_check": dict(by_check),
        "planted": dict(Counter(x["planted"] for x in out)),
        "real_oig_name_hits": sum(1 for x in out if x["outcomes"]["oig_exclusion"] == "unclear"),
        "mismatches": [x["id"] for x in out if x["seed"]["verdict"] != x["seed_expected"]["verdict"]],
        "checks": CHECKS,
    }
    save("results.json", {"summary": summary, "name_cases": name_cases, "files": out})
    print(summary)


if __name__ == "__main__":
    main()
