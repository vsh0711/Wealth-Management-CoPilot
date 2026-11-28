import { useCallback, useEffect, useState } from "react";
import { get, post } from "./api.js";
import { words } from "./states.js";

const REASONS = {
  permission_denied: "This sign-in may not decide on this draft.",
  missing_fields: "Fill in the missing values first.",
  invalid_state: "The draft is not in a state that allows this.",
  invalid_input: "A value was not accepted.",
  stale_draft: "The records changed since this draft was made. Deny it and make a new one.",
  not_found: "This draft is not available to this sign-in.",
};
const EXAMPLES = { trigger_id: "TRG-1", triggered_at_utc: "2026-11-27T09:30:00Z" };

export default function Approvals({ session }) {
  const [list, setList] = useState(null);
  const [open, setOpen] = useState(null);
  const [fields, setFields] = useState({});
  const [message, setMessage] = useState(["", ""]);
  const query = `session_id=${encodeURIComponent(session)}`;

  const refresh = useCallback(
    () => get(`/api/actions?${query}`).then((found) => setList(found.actions),
      (error) => setMessage(["bad", error.message])), [query]);

  useEffect(() => { refresh(); }, [refresh]);

  async function show(id) {
    setMessage(["", ""]);
    setFields({});
    try {
      setOpen(await get(`/api/actions/${encodeURIComponent(id)}?${query}`));
    } catch (error) {
      setOpen(null);
      setMessage(["bad", REASONS[error.code] ?? error.message]);
    }
  }

  async function decide(what) {
    const id = open.action.trace_id;
    try {
      const done = await post(`/api/actions/${encodeURIComponent(id)}/${what}`,
        { session_id: session, ...(what === "approve" ? { fields } : {}) });
      await show(id);
      setMessage(["good", `Now ${words(done.state)}. Nothing was sent or executed.`]);
    } catch (error) {
      await show(id);
      const reason = REASONS[error.code] ?? error.message;
      setMessage(["bad", `${reason} (${error.message})`]);
    }
    refresh();
  }

  const state = open?.action.state;

  return (
    <div className="columns">
      <section className="card">
        <div className="row">
          <h2>Drafts you may see</h2>
          <button onClick={refresh}>Refresh</button>
        </div>
        {list?.length === 0 && (
          <p className="muted">None. Turn dry run off on the Ask screen to save a draft.</p>
        )}
        <ul>
          {list?.map((item) => (
            <li key={item.trace_id}>
              <button className={open?.action.trace_id === item.trace_id ? "entry on" : "entry"}
                onClick={() => show(item.trace_id)}>
                <span className={`badge ${tone(item.state)}`}>{words(item.state)}</span>
                <span>{words(item.action)}</span>
                <small>{item.subject}</small>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="card" aria-live="polite">
        {message[1] && <p className={`message ${message[0]}`} role="status">{message[1]}</p>}
        {!open ? <p className="muted">Choose a draft.</p> : (
          <>
            <div className="row">
              <h2>{words(open.action.action)}</h2>
              <span className={`badge large ${tone(state)}`}>{words(state)}</span>
            </div>
            <p className="muted">
              Asked by {open.action.requester}
              {open.action.approver && ` · decided by ${open.action.approver}`}
            </p>
            <dl>
              {/* The badge above shows the state, so the draft's own copy is not repeated. */}
              {Object.entries(open.action.payload)
                .filter(([name]) => name !== "approval_state").map(([name, value]) => (
                <div key={name}>
                  <dt>{words(name)}</dt>
                  <dd>{Array.isArray(value) ? value.join(", ") : String(value) || "missing"}</dd>
                </div>
              ))}
            </dl>
            {state === "pending_approval" && open.to_fill.map((name) => (
              <label key={name} className="field">
                {words(name)}
                <input value={fields[name] ?? ""} placeholder={`for example ${EXAMPLES[name] ?? ""}`}
                  onChange={(e) => setFields({ ...fields, [name]: e.target.value })} />
              </label>
            ))}
            <div className="controls">
              {state === "pending_approval" && (
                <>
                  <button className="primary" onClick={() => decide("approve")}>Approve</button>
                  <button className="danger" onClick={() => decide("deny")}>Deny</button>
                </>
              )}
              {state === "approved" && (
                <button className="primary" onClick={() => decide("commit")}>
                  Commit (records locally only)
                </button>
              )}
            </div>
            <details className="fold">
              <summary>History ({open.history.length})</summary>
              <ol className="steps">
                {open.history.map((e) => (
                  <li key={e.number}><b>{words(e.event)}</b> <span>{e.session_id} · {e.at.slice(0, 19)}Z</span></li>
                ))}
              </ol>
            </details>
          </>
        )}
      </section>
    </div>
  );
}

function tone(state) {
  return { pending_approval: "wait", approved: "good", committed: "good", denied: "stop" }[state] ?? "quiet";
}
