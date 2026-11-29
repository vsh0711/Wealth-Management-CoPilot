import { useState } from "react";
import { post } from "./api.js";
import { steps } from "./steps.js";
import { describe, words } from "./states.js";

export default function Result({ item, busy, onRetry }) {
  const { response } = item;
  const [label, tone] = describe(response);
  const simulated = response.simulated;

  return (
    <section className="card result" aria-live="polite">
      <div className="row">
        <span className={`badge large ${tone}`}>{label}</span>
        <small>asked as {item.session}</small>
      </div>
      {simulated && (
        <p className="simulated">
          Simulated failure.{" "}
          {simulated.applied ? "This result is not a real fault."
            : "This request never reached that part, so the result is unaffected."}
        </p>
      )}
      <p className="question">{item.prompt}</p>
      <p className="answer">{response.answer}</p>

      <h2>Sources</h2>
      {response.evidence.length === 0 && <p className="muted">No source is cited.</p>}
      <ol className="sources">
        {response.evidence.map((source, number) => (
          <li key={`${source.source}-${number}`}>
            <details>
              <summary>
                <b>{source.source}</b>
                {source.title && <span className="title">{source.title}</span>}
                <small>
                  {source.kind}
                  {source.version != null && ` · version ${String(source.version).slice(0, 8)}`}
                  {source.state && ` · ${words(source.state)}`}
                  {source.effective_date
                    && ` · ${source.kind === "record" ? "dated" : "effective"} ${source.effective_date}`}
                  {source.status && ` · status ${source.status}`}
                  {source.access && ` · access ${source.access}`}
                  {source.file && ` · ${source.file}`}
                  {source.role === "basis" && " · behind this result"}
                  {source.kind === "policy" && !source.executable && " · not to be followed"}
                </small>
              </summary>
              {source.warning && <p className="warning">Warning: {words(source.warning)}</p>}
              {source.used_for && <p className="muted">Used for: {source.used_for}</p>}
              <p>{source.text}</p>
            </details>
          </li>
        ))}
      </ol>

      <details className="fold">
        <summary>Steps taken ({steps(response.decision).length})</summary>
        <ol className="steps">
          {steps(response.decision).map(([name, detail], number) => (
            <li key={number}><b>{name}</b> <span>{detail}</span></li>
          ))}
        </ol>
      </details>
      <details className="fold">
        <summary>Full trace</summary>
        <pre>{JSON.stringify(response, null, 2)}</pre>
      </details>

      <Feedback key={response.request_id} requestId={response.request_id} session={item.session} />
      <button disabled={busy} onClick={onRetry}>Retry without the stored reply</button>
    </section>
  );
}

function Feedback({ requestId, session }) {
  const [rating, setRating] = useState("");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");

  async function save(event) {
    event.preventDefault();
    try {
      await post("/api/feedback", { request_id: requestId, session_id: session, rating, note });
      setMessage("Feedback saved on this computer.");
    } catch (error) {
      setMessage(error.message);
    }
  }

  return (
    <form className="feedback" onSubmit={save}>
      <span>Was this useful?</span>
      {[["up", "Yes"], ["down", "No"]].map(([value, text]) => (
        <button type="button" key={value} aria-pressed={rating === value}
          className={rating === value ? "on" : ""} onClick={() => setRating(value)}>
          {text}
        </button>
      ))}
      <input aria-label="Feedback note" placeholder="Note (optional)" value={note} maxLength="500"
        onChange={(e) => setNote(e.target.value)} />
      <button type="submit" disabled={!rating}>Send feedback</button>
      {message && <small role="status">{message}</small>}
    </form>
  );
}
