"""Run the interviewer against a simulated credentialing coordinator once.

The coordinator is played by Claude from a fixed fact sheet (prompts/coordinator.md),
written from public credentialing practice. The interviewer is the same prompt and
schema the live page uses. Output: data/seed_interview.json (transcript + final map).
"""
import json

import anthropic

from common import MODEL, ROOT, save

INTERVIEWER = (ROOT / "prompts" / "interviewer.md").read_text()
COORDINATOR = (ROOT / "prompts" / "coordinator.md").read_text()
SCHEMA = json.loads((ROOT / "prompts" / "map.schema.json").read_text())
MAX_TURNS = 14


def main():
    client = anthropic.Anthropic()
    iv_msgs = [{"role": "user", "content": "(The coordinator has opened the page. Start the interview.)"}]
    co_msgs = []
    transcript, cost_in, cost_out = [], 0, 0
    result = None
    for turn in range(MAX_TURNS):
        r = client.messages.create(
            model=MODEL, max_tokens=4000,
            system=[{"type": "text", "text": INTERVIEWER, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=iv_msgs,
        )
        cost_in += r.usage.input_tokens + (r.usage.cache_read_input_tokens or 0) + (r.usage.cache_creation_input_tokens or 0)
        cost_out += r.usage.output_tokens
        text = next(b.text for b in r.content if b.type == "text")
        result = json.loads(text)
        transcript.append({"who": "interviewer", "text": result["reply"], "map": result["map"]})
        print(f"[{turn}] Q: {result['reply']}")
        iv_msgs.append({"role": "assistant", "content": text})
        if result["done"]:
            break
        co_msgs.append({"role": "user", "content": result["reply"]})
        c = client.messages.create(
            model=MODEL, max_tokens=1000,
            system=[{"type": "text", "text": COORDINATOR, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low"},
            messages=co_msgs,
        )
        cost_in += c.usage.input_tokens + (c.usage.cache_read_input_tokens or 0) + (c.usage.cache_creation_input_tokens or 0)
        cost_out += c.usage.output_tokens
        answer = next(b.text for b in c.content if b.type == "text").strip()
        co_msgs.append({"role": "assistant", "content": answer})
        transcript.append({"who": "coordinator", "text": answer})
        print(f"     A: {answer}")
        iv_msgs.append({"role": "user", "content": answer})
    save("seed_interview.json", {"model": MODEL, "turns": transcript, "map": result["map"],
                                 "done": result["done"], "tokens": {"input": cost_in, "output": cost_out}})


if __name__ == "__main__":
    main()
