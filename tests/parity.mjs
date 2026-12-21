// Checks that docs/engine.js and pipeline/common.py decide() agree on every file under several maps.
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { decide, CHECKS } from "../docs/engine.js";

const results = JSON.parse(readFileSync(new URL("../data/results.json", import.meta.url)));
const seed = JSON.parse(readFileSync(new URL("../data/seed_interview.json", import.meta.url))).map;
const maps = [seed];
for (const c of CHECKS) {
  const m = structuredClone(seed);
  m.checks[c].use = !m.checks[c].use;
  maps.push(m);
  const r = structuredClone(seed);
  r.checks[c].on_fail = r.checks[c].on_fail === "hold" ? "reject" : "hold";
  maps.push(r);
}
const compactOff = structuredClone(seed);
compactOff.checks.license_in_assignment_state.accept_compact = !compactOff.checks.license_in_assignment_state.accept_compact;
maps.push(compactOff);
const cases = results.files.map((f) => f.outcomes);
const py = JSON.parse(execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, "pipeline")
from common import decide
d = json.load(sys.stdin)
print(json.dumps([[decide(o, m)["verdict"] for o in d["cases"]] for m in d["maps"]]))
`], { input: JSON.stringify({ cases, maps }), cwd: new URL("..", import.meta.url).pathname }));
let bad = 0;
maps.forEach((m, i) => cases.forEach((o, j) => { if (decide(o, m).verdict !== py[i][j]) bad++; }));
console.log(`${maps.length} maps x ${cases.length} files, ${bad} disagreements`);
process.exit(bad ? 1 : 0);
