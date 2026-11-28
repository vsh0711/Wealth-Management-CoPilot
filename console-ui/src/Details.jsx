import { words } from "./states.js";

function Block({ title, summary, children }) {
  return (
    <div className="block">
      <h2>{title}</h2>
      <p>{summary}</p>
      {children && <details><summary>More</summary>{children}</details>}
    </div>
  );
}

const number = (value) => (value == null ? "not available" : value.toLocaleString());

export default function Details({ response }) {
  const { decision, metrics } = response;
  const unique = [...new Set(decision.models.map((m) => `${m.role}: ${m.artifact_id}`))];
  const retrievers = [...new Set(decision.retrieval.map((r) => r.retriever))];
  const signals = Object.entries(decision.signals ?? {});

  return (
    <aside className="card details" aria-label="How this was decided">
      <Block title="Why" summary={words(decision.rationale)}>
        <p>Route: {words(decision.route)}</p>
        <ul>
          {decision.alternatives.map((a, i) => (
            <li key={i}>Not chosen: {a.path} — {a.rejected}</li>
          ))}
        </ul>
        {signals.length > 0 && (
          <table>
            <thead><tr><th>Router signal</th><th>Label</th><th>Confidence</th></tr></thead>
            <tbody>
              {signals.map(([head, value]) => (
                <tr key={head}><td>{words(head)}</td><td>{words(value.label)}</td><td>{value.confidence}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </Block>

      <Block title="Models" summary={unique.length
        ? `${[...new Set(decision.models.map((m) => m.role))].join(", ")} used`
        : decision.cache_hit ? "None run: stored reply" : "No model was run"}>
        {unique.length > 0 && <ul>{unique.map((line) => <li key={line}><code>{line}</code></li>)}</ul>}
      </Block>

      <Block title="Search" summary={decision.retrieval.length
        ? `${retrievers.join(", ")} · ${decision.retrieval.length} round(s)` : "No search was run"}>
        {decision.retrieval.length > 0 && decision.retrieval.map((round) => (
          <div key={round.round}>
            <p>Round {round.round}: {round.retriever} ({words(round.mode)}). {round.reason}.</p>
            <ul>
              {round.passages.map((p) => (
                <li key={p.chunk_id}>
                  {p.chunk_id}: {p.label} {p.confidence}{p.excluded ? " · excluded" : ""}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </Block>

      <Block title="Tokens and time" summary={
        `${number(metrics.input_tokens)} in · ${number(metrics.output_tokens)} out · ${(metrics.latency_ms / 1000).toFixed(2)} s`}>
        <p>Token counts: {metrics.token_source}. They are counted by the local models; there is no paid service.</p>
        <ul>
          {decision.models.map((m, i) => (
            <li key={i}>{m.role}: {number(m.input_tokens)} in, {number(m.output_tokens)} out, {Math.round(m.latency_ms)} ms</li>
          ))}
        </ul>
        {decision.budget?.output_limit != null && (
          <p>Writer limits: {decision.budget.input_limit} in, {decision.budget.output_limit} out.</p>
        )}
      </Block>

      {/* Problems are never folded away. */}
      <div className="block">
        <h2>Errors and fallback</h2>
        {decision.errors.length === 0 && !decision.fallback ? <p>None</p> : (
          <ul className="problems">
            {decision.errors.map((e, i) => <li key={i}>Error: {words(e)}</li>)}
            {decision.fallback && <li>Fallback: {decision.fallback}</li>}
          </ul>
        )}
      </div>
    </aside>
  );
}
