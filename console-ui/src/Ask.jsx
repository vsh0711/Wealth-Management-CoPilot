import { useEffect, useRef, useState } from "react";
import { get, post } from "./api.js";
import Details from "./Details.jsx";
import Result from "./Result.jsx";
import { describe } from "./states.js";

const FAILURES = { provider: "Model provider fails (429)", tool: "A tool returns bad output" };

export default function Ask({ meta, session }) {
  const [prompt, setPrompt] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [simulate, setSimulate] = useState("");
  const [history, setHistory] = useState([]);
  const [chosen, setChosen] = useState(0);
  const [pending, setPending] = useState(null);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const counter = useRef(0);
  const [live, setLive] = useState({ steps: [], cancelling: false });
  const ticket = useRef("");

  useEffect(() => {
    if (!pending) return undefined;
    const started = Date.now();
    setSeconds(0);
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 250);
    const watch = setInterval(async () => {
      try {
        setLive(await get(`/api/progress/${ticket.current}?session_id=${encodeURIComponent(pending.session)}`));
      } catch {
        // The request has just finished, or has not started yet.
      }
    }, 300);
    return () => { clearInterval(timer); clearInterval(watch); };
  }, [pending]);

  async function submit(asked) {
    setError("");
    ticket.current = crypto.randomUUID();
    setLive({ steps: [], cancelling: false });
    setPending(asked);
    try {
      const response = await post("/api/ask", {
        session_id: asked.session, prompt: asked.prompt, dry_run: asked.dryRun,
        simulate: asked.simulate || null, retry: asked.retry ?? false,
        ticket: ticket.current,
      });
      const key = ++counter.current;
      setHistory((old) => [{ ...asked, key, response }, ...old]);
      setChosen(key);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPending(null);
    }
  }

  async function cancel() {
    try {
      await post("/api/cancel", { ticket: ticket.current, session_id: pending.session });
      setLive((old) => ({ ...old, cancelling: true }));
    } catch (failure) {
      setError(failure.message);
    }
  }

  function onSubmit(event) {
    event.preventDefault();
    if (prompt.trim() && !pending) submit({ prompt: prompt.trim(), session, dryRun, simulate });
  }

  const current = history.find((item) => item.key === chosen);

  return (
    <>
      <form className="card ask" onSubmit={onSubmit}>
        <label htmlFor="prompt">Your request</label>
        <textarea id="prompt" rows="3" value={prompt} maxLength={meta.max_prompt_characters}
          placeholder="Ask about a policy or record, or ask for a draft"
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) onSubmit(e);
          }} />
        <div className="controls">
          <label className="check">
            <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
            Dry run <small>{dryRun ? "drafts are shown, not saved" : "drafts are saved for approval"}</small>
          </label>
          <label className="check">
            Simulate failure
            <select value={simulate} onChange={(e) => setSimulate(e.target.value)}>
              <option value="">Off</option>
              {meta.simulations.map((name) => (
                <option key={name} value={name}>{FAILURES[name] ?? name}</option>
              ))}
            </select>
          </label>
          <button type="submit" className="primary" disabled={!prompt.trim() || !!pending}>
            Submit
          </button>
        </div>
      </form>

      {pending && (
        <div className="card pending" role="status">
          <span className="spinner" aria-hidden="true" />
          Working on “{pending.prompt}” · {seconds}s
          <button type="button" onClick={cancel} disabled={live.cancelling}>
            {live.cancelling ? "Stopping after this step" : "Cancel"}
          </button>
          <ol className="live">
            {live.steps.map(([name, detail], i) => (
              <li key={i}>{name}{detail ? ` · ${detail}` : ""}</li>
            ))}
          </ol>
        </div>
      )}
      {error && <p className="card error" role="alert">{error}</p>}

      {current ? (
        <div className="columns">
          <Result item={current} busy={!!pending}
            onRetry={() => submit({ ...current, retry: true })} />
          <Details response={current.response} />
        </div>
      ) : (
        !pending && <p className="empty">No requests yet.</p>
      )}

      {history.length > 0 && (
        <section className="card history">
          <div className="row">
            <h2>This session’s requests</h2>
            <button onClick={() => { setHistory([]); setError(""); }}>Clear history</button>
          </div>
          <ul>
            {history.map((item) => {
              const [label, tone] = describe(item.response);
              return (
                <li key={item.key}>
                  <button className={item.key === chosen ? "entry on" : "entry"}
                    onClick={() => setChosen(item.key)}>
                    <span className={`badge ${tone}`}>{label}</span>
                    <span>{item.prompt}</span>
                    <small>{item.session}</small>
                  </button>
                </li>
              );
            })}
          </ul>
          <small>Clearing removes this list only. Saved traces, drafts and feedback remain.</small>
        </section>
      )}
    </>
  );
}
