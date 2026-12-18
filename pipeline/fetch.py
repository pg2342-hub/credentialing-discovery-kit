"""Pull the public primary sources: NPPES (NPI registry API) and the OIG LEIE list.

Writes data/nppes_pool.json (reduced NPPES records, no addresses) and
data/leie_hits.json (LEIE nurses and PAs whose NPI is still in NPPES), plus
data/tmp/leie_index.json (name+state keys and NPIs, not committed).
Runs in GitHub Actions; needs only the public internet.
"""
import csv
import io
import json
import random
import time
import urllib.parse
import urllib.request

from common import DATA, save

API = "https://npiregistry.cms.hhs.gov/api/"
LEIE = "https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv"
UA = {"User-Agent": "credentialing-discovery-kit (public data demo)"}

QUERIES = [  # (taxonomy description, state)
    ("Registered Nurse", "TX"), ("Registered Nurse", "FL"), ("Registered Nurse", "AZ"),
    ("Registered Nurse", "GA"), ("Registered Nurse", "OH"), ("Registered Nurse", "CA"),
    ("Registered Nurse", "NY"), ("Nurse Practitioner", "TX"), ("Nurse Practitioner", "CA"),
    ("Nurse Practitioner", "NY"), ("Physician Assistant", "FL"), ("Physician Assistant", "CA"),
    ("Licensed Practical Nurse", "TX"), ("Licensed Practical Nurse", "OH"),
]


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception:  # retry transient registry errors
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def reduce(rec):
    b = rec.get("basic", {})
    return {
        "npi": str(rec["number"]),
        "first": (b.get("first_name") or "").title(),
        "middle": (b.get("middle_name") or "").title(),
        "last": (b.get("last_name") or "").title(),
        "credential": b.get("credential") or "",
        "status": b.get("status") or "",
        "enumeration_date": b.get("enumeration_date") or "",
        "last_updated": b.get("last_updated") or "",
        "taxonomies": [
            {"code": t.get("code", ""), "desc": t.get("desc", ""), "state": t.get("state") or "",
             "license": t.get("license") or "", "primary": bool(t.get("primary"))}
            for t in rec.get("taxonomies", [])
        ],
    }


def nppes(params):
    q = {"version": "2.1", "enumeration_type": "NPI-1", "limit": "200", **params}
    return json.loads(get(API + "?" + urllib.parse.urlencode(q))).get("results", [])


def main():
    rng = random.Random(20261218)
    pool = {}
    for desc, state in QUERIES:
        recs = [reduce(r) for r in nppes({"taxonomy_description": desc, "state": state})]
        recs = [r for r in recs if r["status"] == "A" and r["first"] and r["last"]]
        rng.shuffle(recs)
        for r in recs[:40]:
            r["query"] = f"{desc}|{state}"
            pool[r["npi"]] = r
        print(f"{desc} {state}: {len(recs)} usable")
        time.sleep(0.5)
    save("nppes_pool.json", list(pool.values()))

    rows = list(csv.DictReader(io.StringIO(get(LEIE).decode("latin-1"))))
    print(f"LEIE rows: {len(rows)}")
    index = sorted({f"{r['LASTNAME'].strip().title()}|{r['FIRSTNAME'].strip().title()}|{r['STATE'].strip()}"
                    for r in rows if r["LASTNAME"].strip() and r["FIRSTNAME"].strip()})
    (DATA / "tmp").mkdir(exist_ok=True)
    npis = sorted({r["NPI"].strip() for r in rows if r["NPI"].strip() not in ("", "0000000000")})
    # Not committed: the full list stays in the workflow run, only per-file results are saved.
    save("tmp/leie_index.json", {"source": LEIE, "rows": len(rows), "keys": index, "npis": npis})
    nurses = [r for r in rows if r["NPI"].strip() not in ("", "0000000000")
              and r["EXCLDATE"] >= "20230101"
              and any(w in (r["GENERAL"] + " " + r["SPECIALTY"]).upper()
                      for w in ("NURS", "PHYSICIAN ASSISTANT"))]
    rng.shuffle(nurses)
    hits = []
    for r in nurses[:60]:
        res = nppes({"number": r["NPI"].strip()})
        time.sleep(0.3)
        if not res:
            continue
        rec = reduce(res[0])
        if not any(t["state"] for t in rec["taxonomies"]):
            continue
        rec["leie"] = {"excl_type": r["EXCLTYPE"], "excl_date": r["EXCLDATE"],
                       "specialty": r["SPECIALTY"].strip(), "state": r["STATE"].strip()}
        hits.append(rec)
        if len(hits) >= 14:
            break
    print(f"LEIE nurses/PAs still in NPPES: {len(hits)}")
    save("leie_hits.json", hits)


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    main()
