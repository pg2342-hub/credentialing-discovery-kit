"""Build 200 credentialing files and run the code checks on them.

The primary-source side of every file is a real NPPES record (and, for the
excluded clinicians, a real LEIE entry). The submission side, what a recruiter
typed into the agency's system, is generated here: most copy the record, and a
set get one realistic problem each (nickname, new last name, mistyped NPI,
wrong role, a state without a license, a compact-state license, an NPI that is
not in the registry). Each file keeps the problem it was given as `planted`.

Outputs data/files.json. Name differences are marked 'judge' for the agent.
"""
import json
import random
import time
import urllib.parse
import urllib.request

from common import DATA, NLC_MEMBERS, NLC_NON_MEMBERS, load, npi_check_digit_ok, role_for_taxonomy, save

NICK = {"Katherine": "Kate", "Catherine": "Cathy", "Elizabeth": "Liz", "Jennifer": "Jen", "Jessica": "Jess",
        "Michael": "Mike", "Christopher": "Chris", "Robert": "Bob", "William": "Will", "Patricia": "Trish",
        "Margaret": "Peggy", "Rebecca": "Becky", "Kimberly": "Kim", "Stephanie": "Steph", "Samantha": "Sam",
        "Deborah": "Debbie", "Christina": "Tina", "Melissa": "Missy", "Jonathan": "Jon", "Daniel": "Dan",
        "Matthew": "Matt", "Joseph": "Joe", "Victoria": "Tori", "Alexandra": "Alex", "Nicholas": "Nick",
        "Amanda": "Mandy", "Ashley": "Ash", "Cynthia": "Cindy", "Susan": "Sue", "Pamela": "Pam",
        "Teresa": "Terri", "Kathleen": "Kathy", "Abigail": "Abby", "Benjamin": "Ben", "Anthony": "Tony"}
OTHER_LAST = ["Alvarez", "Brennan", "Castillo", "Donovan", "Ellison", "Fischer", "Gallagher", "Hendricks",
              "Iverson", "Jacobs", "Kowalski", "Lindqvist", "Moreno", "Nakamura", "Okafor", "Petrov"]
WRONG_ROLE = {"RN": "NP", "LPN": "RN", "NP": "PA", "PA": "NP"}
API = "https://npiregistry.cms.hhs.gov/api/"


def roles(rec):
    return {r for t in rec["taxonomies"] if (r := role_for_taxonomy(t["code"]))}


def primary_role(rec):
    for t in sorted(rec["taxonomies"], key=lambda t: not t["primary"]):
        if r := role_for_taxonomy(t["code"]):
            return r
    return None


def license_states(rec):
    return sorted({t["state"] for t in rec["taxonomies"] if t["state"] and role_for_taxonomy(t["code"])})


def typo(npi, rng):
    for _ in range(50):
        i = rng.randrange(0, 9)
        s = list(npi)
        s[i], s[i + 1] = s[i + 1], s[i]
        s = "".join(s)
        if s != npi and not npi_check_digit_ok(s):
            return s
    s = list(npi)
    s[9] = str((int(s[9]) + 3) % 10)
    return "".join(s)


def unregistered_npi(rng):
    """A well-formed NPI that the registry does not return (checked live)."""
    while True:
        body = "1" + "".join(str(rng.randrange(10)) for _ in range(8))
        for d in range(10):
            cand = body + str(d)
            if npi_check_digit_ok(cand):
                break
        q = urllib.parse.urlencode({"version": "2.1", "number": cand})
        with urllib.request.urlopen(urllib.request.Request(API + "?" + q, headers={"User-Agent": "credentialing-discovery-kit"}), timeout=60) as r:
            if not json.loads(r.read()).get("results"):
                return cand
        time.sleep(0.3)


def outcomes(sub, rec, leie):
    """Code checks. name_match returns 'judge' when the names differ."""
    o = {}
    if not npi_check_digit_ok(sub["npi"]):
        o["npi_format"] = "fail"
        for k in ("npi_in_registry", "name_match", "role_match", "license_in_assignment_state"):
            o[k] = "skipped"
    else:
        o["npi_format"] = "pass"
        if rec is None:
            o["npi_in_registry"] = "fail"
            for k in ("name_match", "role_match", "license_in_assignment_state"):
                o[k] = "skipped"
        else:
            o["npi_in_registry"] = "pass"
            same = (sub["first"].lower(), sub["last"].lower()) == (rec["first"].lower(), rec["last"].lower())
            o["name_match"] = "pass" if same else "judge"
            o["role_match"] = "pass" if sub["role"] in roles(rec) else "fail"
            states = license_states(rec)
            if sub["assignment_state"] in states:
                o["license_in_assignment_state"] = "pass"
            elif (sub["role"] in ("RN", "LPN") and sub["assignment_state"] in NLC_MEMBERS
                  and any(s in NLC_MEMBERS for s in states)):
                o["license_in_assignment_state"] = "compact"
            else:
                o["license_in_assignment_state"] = "fail"
    keys = {f"{sub['last']}|{sub['first']}|{s}" for s in {sub["assignment_state"], *(license_states(rec) if rec else [])}}
    if rec and rec.get("leie") or sub["npi"] in leie["npis"]:
        o["oig_exclusion"] = "fail"
    elif keys & leie["keys"]:
        o["oig_exclusion"] = "unclear"
    else:
        o["oig_exclusion"] = "pass"
    return o


def main():
    rng = random.Random(7)
    pool = [r for r in load("nppes_pool.json") if primary_role(r)]
    leie_hits = load("leie_hits.json")
    idx = json.loads((DATA / "tmp" / "leie_index.json").read_text())
    leie = {"keys": set(idx["keys"]), "npis": set(idx["npis"])}
    leie_npis = {r["npi"] for r in leie_hits}
    pool = [r for r in pool if r["npi"] not in leie_npis]
    rng.shuffle(pool)

    plan = (["nickname"] * 14 + ["new_last_name"] * 8 + ["npi_typo"] * 10 + ["wrong_role"] * 12
            + ["unlicensed_state"] * 16 + ["compact_state"] * 18 + ["not_in_registry"] * 4)
    files, used = [], set()

    def take(pred):
        for r in pool:
            if r["npi"] not in used and pred(r):
                used.add(r["npi"])
                return r
        raise SystemExit("pool too small for plan")

    def base(rec):
        st = license_states(rec)
        return {"first": rec["first"], "last": rec["last"], "role": primary_role(rec), "npi": rec["npi"],
                "assignment_state": rng.choice(st) if st else "TX"}

    for kind in plan:
        if kind == "nickname":
            rec = take(lambda r: r["first"] in NICK and license_states(r))
            sub = base(rec) | {"first": NICK[rec["first"]]}
        elif kind == "new_last_name":
            rec = take(lambda r: license_states(r))
            sub = base(rec) | {"last": rng.choice([n for n in OTHER_LAST if n != rec["last"]])}
        elif kind == "npi_typo":
            rec = take(lambda r: license_states(r))
            sub = base(rec)
            sub["npi"] = typo(rec["npi"], rng)
        elif kind == "wrong_role":
            rec = take(lambda r: license_states(r) and len(roles(r)) == 1)
            sub = base(rec)
            sub["role"] = WRONG_ROLE[sub["role"]]
        elif kind == "unlicensed_state":
            rec = take(lambda r: license_states(r) and not (set(license_states(r)) & NLC_NON_MEMBERS))
            sub = base(rec) | {"assignment_state": rng.choice(sorted(NLC_NON_MEMBERS))}
        elif kind == "compact_state":
            rec = take(lambda r: primary_role(r) in ("RN", "LPN")
                       and set(license_states(r)) <= NLC_MEMBERS and license_states(r))
            sub = base(rec) | {"assignment_state": rng.choice(sorted(NLC_MEMBERS - set(license_states(rec))))}
        elif kind == "not_in_registry":
            rec = take(lambda r: license_states(r))
            sub = base(rec)
            sub["npi"] = unregistered_npi(rng)
            rec = None
        files.append({"planted": kind, "sub": sub, "rec": rec})
    leie_ok = [r for r in leie_hits if primary_role(r) and license_states(r)]
    for r in leie_ok[:12]:
        sub = base(r)
        files.append({"planted": "oig_excluded", "sub": sub, "rec": r})
    while len(files) < 200:
        rec = take(lambda r: license_states(r))
        files.append({"planted": "none", "sub": base(rec), "rec": rec})

    rng.shuffle(files)
    out = []
    for i, f in enumerate(files, 1):
        f["id"] = f"F{i:03d}"
        f["outcomes"] = outcomes(f["sub"], f["rec"], leie)
        out.append({"id": f["id"], **f})
    save("files.json", out)
    from collections import Counter
    print(Counter(f["planted"] for f in out))
    print("judge:", sum(f["outcomes"]["name_match"] == "judge" for f in out),
          "oig unclear:", sum(f["outcomes"]["oig_exclusion"] == "unclear" for f in out))


if __name__ == "__main__":
    main()
