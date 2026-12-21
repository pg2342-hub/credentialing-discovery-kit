# Credentialing Discovery Kit

A discovery interview turns a credentialing coordinator's answers into a process map, and an agent runs that map on clinician files checked against public sources.

**Demo:** https://pranavgudise.dev/credentialing-discovery-kit/

## What it does

1. **Interview.** An interviewer agent (Claude Opus 5.5) asks a staffing agency's credentialing coordinator, one question at a time, how they clear a clinician's file before it goes to a hospital. Each answer updates a process map: which checks to run, whether a failure holds the file for a person or sends it back, whether a compact-state nurse is held for a multistate check, who signs off, and which steps stay with people. On the demo page you can answer the interviewer yourself.
2. **Files.** 200 submissions built from real records in the CMS NPPES NPI registry, with problems planted on purpose: mistyped NPIs, NPIs not in the registry, nicknames, new last names, wrong roles, missing state licenses, compact-state licenses, and clinicians on the HHS OIG exclusion list (LEIE).
3. **Checks.** Code runs what code can decide: the NPI check digit, the registry lookup, role against provider taxonomy, license state against the Nurse Licensure Compact, and the OIG list by NPI or by name and state.
4. **Judgment.** For files code can't settle, the agent judges whether two names are the same person and writes a note for the coordinator plus any message that should go out (never to a candidate about an OIG match). Three runs per file through the Message Batches API.
5. **Decision.** The map decides each file: cleared, held for a person, or sent back. `pipeline/common.py` and `docs/engine.js` hold the same rule; `tests/parity.mjs` checks they agree.

## Results (run of 2026-12-18)

- The simulated interview finished in 11 interviewer turns and produced a map with all six checks, a named approver and 12 steps that stay with people. It also surfaced a gap: the coordinator treats a confirmed OIG match as a dead file, not a fixable send-back, which a two-outcome map can't express.
- Under that map: 120 files cleared, 40 held, 40 sent back. Every verdict matched the planted problem (200 of 200).
- Name judgment: 22 of 22 correct (nicknames cleared, new last names held), all three runs agreeing on all 22.
- One real same-name, same-state OIG record surfaced on a file with no planted OIG problem and was held for review.
- Model cost: about $1.02 for 94 files x 3 judgment runs, plus at most $0.67 for the seed interview.

## Run it yourself

Python 3.11 and `ANTHROPIC_API_KEY`.

```
pip install anthropic
python pipeline/fetch.py          # NPPES API + LEIE CSV
python pipeline/build_files.py    # 200 files and code checks
python pipeline/seed_interview.py # interviewer vs simulated coordinator
python pipeline/agent.py          # judgment, Message Batches, 3 runs
python pipeline/score.py
python scripts/build_demo.py      # docs/data.json
python -m pytest tests && node tests/parity.mjs
```

The GitHub Actions workflow `pipeline.yml` runs the same steps.

## Data

NPPES and LEIE are public. Submissions are generated from those records; the coordinator in the recorded interview is simulated. The page shows names as initials (first names kept where a nickname call needs them) and masks NPIs and license numbers.
