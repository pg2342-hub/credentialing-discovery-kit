// The decision rule the agent applies to a process map. Mirrors pipeline/common.py decide();
// tests/parity.mjs checks the two agree on every file.
export const CHECKS = ["npi_format", "npi_in_registry", "name_match", "role_match",
  "license_in_assignment_state", "oig_exclusion"];
const RANK = { clear: 0, hold: 1, reject: 2 };

export function decide(outcomes, map) {
  const reasons = [];
  let verdict = "clear";
  for (const name of CHECKS) {
    const c = map.checks[name];
    if (!c || !c.use) continue;
    const o = outcomes[name] ?? "skipped";
    let action = null;
    if (o === "fail") action = c.on_fail;
    else if (o === "unclear") action = "hold";
    else if (o === "compact") action = c.accept_compact ? "hold" : c.on_fail;
    if (action) {
      reasons.push({ check: name, action, outcome: o });
      if (RANK[action] > RANK[verdict]) verdict = action;
    }
  }
  return { verdict, reasons };
}
