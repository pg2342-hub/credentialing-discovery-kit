"""The agent's judgment step, run as one Message Batch, three runs per file.

Code has already run every check it can (pipeline/build_files.py). Claude is asked
only where judgment or writing is needed: whether a different name on the
submission is the same person as the registry record, and the note a coordinator
reads plus the message a candidate or recruiter gets for each problem found.
Files where every check passed are not sent. Output: data/agent_runs.json.
"""
import json
import sys
import time

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from common import MODEL, load, save

RUNS = 3
SYSTEM = """You are the judgment step of a credentialing agent at a healthcare staffing agency. Code has already compared a recruiter's submission with public primary sources (the NPPES NPI registry and the HHS OIG exclusion list) and recorded each check's outcome. You receive the submission, the registry record when one was found, and the outcomes.

1. name_judgment. If name_match is "judge", decide whether the submitted name and the registry name are the same person, using only what is in front of you: "yes" when the difference is a common nickname, initial or spelling variant of the same first name with the same last name; "unclear" when the last name differs (a marriage or legal name change cannot be confirmed from these sources) or the first names are not clearly the same name; "no" only when nothing about the names lines up. If name_match is not "judge", return "not_needed". Give a one-sentence reason.

2. notes. For every check whose outcome is fail, unclear or compact, and for name_match when your answer is not "yes", write:
- coordinator_note: one or two sentences for the credentialing coordinator: what was found, in plain words, with the source, and the single next step.
- outside_message: the short message that should go out, or "" if nothing needs to go out yet. A mistyped NPI, a name change or a missing state license is asked of the candidate. A role entered wrong is sent back to the recruiter. Never tell a candidate they matched the OIG exclusion list; that goes only to the coordinator and outside_message is "".
Use the check names exactly as given. Do not invent facts that are not in the input."""

SCHEMA = {
    "type": "object",
    "properties": {
        "name_judgment": {
            "type": "object",
            "properties": {"same_person": {"type": "string", "enum": ["yes", "unclear", "no", "not_needed"]},
                           "reason": {"type": "string"}},
            "required": ["same_person", "reason"], "additionalProperties": False},
        "notes": {"type": "array", "items": {
            "type": "object",
            "properties": {"check": {"type": "string", "enum": ["npi_format", "npi_in_registry", "name_match", "role_match",
                                                                "license_in_assignment_state", "oig_exclusion"]},
                           "coordinator_note": {"type": "string"}, "outside_message": {"type": "string"}},
            "required": ["check", "coordinator_note", "outside_message"], "additionalProperties": False}},
    },
    "required": ["name_judgment", "notes"], "additionalProperties": False,
}


def needs_model(f):
    return any(v in ("fail", "unclear", "compact", "judge") for v in f["outcomes"].values())


def payload(f):
    rec = f["rec"]
    return json.dumps({
        "submission": f["sub"],
        "registry_record": None if rec is None else {
            k: rec[k] for k in ("npi", "first", "middle", "last", "credential", "enumeration_date", "taxonomies")},
        "oig_record": (rec or {}).get("leie"),
        "outcomes": f["outcomes"],
    }, ensure_ascii=False)


def main():
    files = [f for f in load("files.json") if needs_model(f)]
    only = set(sys.argv[1:])
    if only:
        files = [f for f in files if f["id"] in only]
    client = anthropic.Anthropic()
    reqs = [Request(custom_id=f"{f['id']}-r{k}", params=MessageCreateParamsNonStreaming(
        model=MODEL, max_tokens=4000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": payload(f)}]))
        for f in files for k in range(1, RUNS + 1)]
    batch = client.messages.batches.create(requests=reqs)
    print(f"batch {batch.id}: {len(reqs)} requests for {len(files)} files")
    while (b := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        time.sleep(30)
    out, usage = {}, {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}
    for res in client.messages.batches.results(batch.id):
        fid, run = res.custom_id.rsplit("-r", 1)
        if res.result.type != "succeeded":
            out.setdefault(fid, {})[run] = {"error": res.result.type}
            continue
        m = res.result.message
        usage["input"] += m.usage.input_tokens
        usage["cache_read"] += m.usage.cache_read_input_tokens or 0
        usage["cache_write"] += m.usage.cache_creation_input_tokens or 0
        usage["output"] += m.usage.output_tokens
        text = next(x.text for x in m.content if x.type == "text")
        out.setdefault(fid, {})[run] = json.loads(text)
    # Batch price is half of $4 in / $20 out per million; cache reads $0.20, writes 1.25x input.
    usd = (usage["input"] * 4 + usage["cache_write"] * 5 + usage["cache_read"] * 0.2 + usage["output"] * 20) / 1e6 / 2
    prev = load("agent_runs.json") if only else {"runs": {}}
    runs = prev.get("runs", {}) | out
    save("agent_runs.json", {"model": MODEL, "batch": batch.id, "runs_per_file": RUNS, "runs": runs,
                             "usage": usage, "usd": round(usd, 4)})
    print(f"done: {len(out)} files, ${usd:.4f}")


if __name__ == "__main__":
    main()
