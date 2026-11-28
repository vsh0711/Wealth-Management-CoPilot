import { useEffect, useState } from "react";
import { get } from "./api.js";
import Approvals from "./Approvals.jsx";
import Ask from "./Ask.jsx";
import { words } from "./states.js";

export default function App() {
  const [meta, setMeta] = useState(null);
  const [failed, setFailed] = useState("");
  const [tab, setTab] = useState("ask");
  const [session, setSession] = useState("");

  useEffect(() => {
    get("/api/meta").then((found) => {
      setMeta(found);
      const first = found.sessions.find((s) => s.role === "advisor" && !s.revoked);
      setSession((first ?? found.sessions[0]).session_id);
    }, (error) => setFailed(error.message));
  }, []);

  if (failed) return <p className="page error" role="alert">{failed}</p>;
  if (!meta) return <p className="page">Loading…</p>;

  return (
    <>
      <header className="bar">
        <h1>Operations Copilot</h1>
        <nav aria-label="Screens">
          {[["ask", "Ask"], ["approvals", "Approvals"]].map(([key, label]) => (
            <button key={key} className={tab === key ? "tab on" : "tab"}
              aria-current={tab === key ? "page" : undefined} onClick={() => setTab(key)}>
              {label}
            </button>
          ))}
        </nav>
        <label className="who">
          <span>Test sign-in</span>
          <select value={session} onChange={(e) => setSession(e.target.value)}>
            {meta.sessions.map((s) => (
              <option key={s.session_id} value={s.session_id}>
                {s.session_id} · {words(s.role)} · {s.tenant_id}{s.revoked ? " · revoked" : ""}
              </option>
            ))}
          </select>
        </label>
      </header>
      <p className="notice">{meta.notice}</p>
      <main className="page">
        {/* The Ask screen stays mounted, so switching screens keeps the history. */}
        <div hidden={tab !== "ask"}><Ask meta={meta} session={session} /></div>
        {tab === "approvals" && <Approvals key={session} session={session} />}
      </main>
    </>
  );
}
