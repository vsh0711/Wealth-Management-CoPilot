import { words } from "./states.js";

// The trace, in the order the engine works. Only what the trace records is shown.
export function steps(decision) {
  const found = [];
  const add = (name, detail = "") => found.push([name, detail]);
  const rules = decision.safety?.request_rules;
  for (const tool of decision.tools.filter((t) => t.tool === "simulation"))
    add("Simulated failure", tool.failure);
  if (decision.cache_hit) add("Stored reply used", "nothing was run again");
  if (decision.tools.some((t) => t.tool === "index_reload")) add("Index", "loaded the updated index");
  if (rules) add("Fixed safety rules", rules.length ? `matched: ${rules.map(words).join(", ")}` : "none matched");
  if (decision.action) {
    for (const tool of decision.tools.filter((t) => t.steps))
      for (const step of tool.steps) add(`Agent: ${words(step.name)}`, words(step.status));
  }
  if (decision.models.some((m) => m.role === "router")) add("Router", "read the request");
  for (const tool of decision.tools) {
    if (tool.tool === "record_lookup")
      add("Record lookup", tool.found.length ? `found ${tool.found.join(", ")}` : "no record found");
  }
  for (const round of decision.retrieval)
    add(`Search round ${round.round}`,
      `${round.retriever}, ${round.passages.length} new passage(s) judged`);
  for (const tool of decision.tools) {
    if (tool.tool === "calculator" && (tool.results.length || tool.missing))
      add("Calculator", tool.missing ? `missing ${words(tool.missing)}` : tool.results.join(", "));
    if (tool.tool === "provider")
      for (const event of tool.events)
        add("Provider attempt", `${event.attempt}: ${event.failure}`);
    if (tool.tool === "answer_retry")
      add("Writer retry", tool.used ? "used" : "not used");
  }
  if (decision.models.some((m) => m.role === "writer")) add("Writer", "wrote a reply for checking");
  add("Result", words(decision.state));
  return found;
}
