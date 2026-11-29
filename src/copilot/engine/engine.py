"""One request in, one response and trace out.

Order: permission, fixed safety rules, cache, router, records, retrieval with the judge,
figures, writer, checks, citations. Hard limits (safety, permission, document versions)
come first and no model can overrule them. Within them the engine takes the cheapest path
that is confident enough: a fixed reply costs no generation; otherwise it retrieves and
writes. Cases and record IDs never choose a model.
"""

import json
import re
import time
from dataclasses import asdict
from pathlib import Path

from copilot.agent.agent import SEVERAL
from copilot.domain.errors import DomainError
from copilot.domain.facts import PREFIX
from copilot.domain.record_text import describe_record
from copilot.engine import cache as caching
from copilot.engine import abstention, access, computed, guards, holdback, provider
from copilot.engine.contracts import Cancelled, Request, Trace
from copilot.engine.provenance import Provenance
from copilot.writer import checks, output

REFUSED = ("secret_request", "injection", "forbidden_action")
NO_SOURCE = ("market_data", "out_of_scope")
THINGS = {"goals": "plan", "trading_limits": "pod, position or strategy",
          "orders_exposure": "order", "complaints": "complaint", "incidents_runbooks": "incident",
          "onboarding": "applicant", "redemption": "request"}


class Engine:
    def __init__(self, settings: dict, sessions, router, evidence, writer, records, data,
                 safety, reference_date, log: Path | None = None, through=provider.local,
                 sleep=time.sleep, agent=None):
        self.settings, self.sessions, self.router = settings, sessions, router
        self.evidence, self.writer, self.records, self.data = evidence, writer, records, data
        self.safety, self.reference_date, self.log = safety, reference_date, log
        self.through, self.sleep = through, sleep
        self.agent = agent  # without one, drafts are written by the writer
        self.cache = caching.Cache(settings["cache"]["entries"])
        self.holdback = holdback.Rules() if settings["fixes"]["hold_back"] else None
        self.refresh = None  # loads an updated index, if the builder gave a way to
        self.provenance = Provenance(records, lambda: self.evidence.keyword.index, self._states)

    # ---- entry ------------------------------------------------------------------

    def handle(self, body: dict, fresh: bool = False, simulated: str | None = None,
               watch=None) -> dict:
        """`fresh` skips a stored reply, for a retry. `simulated` names an injected failure,
        so that the trace says it was not real."""
        began = time.perf_counter()
        request = Request.parse(body)
        trace = Trace(request.request_id)
        trace.watch = watch
        if self.refresh is not None and self.refresh():
            trace.tools.append({"tool": "index_reload"})
        if simulated:
            trace.tools.append({"tool": "simulation", "failure": simulated})
        try:
            result = self._handle(request, trace, fresh)
        except Cancelled:
            result = self._fixed(trace, "cancelled", "cancelled", "cancelled",
                                 "the person asking stopped the request")
        except provider.ProviderTimeout as exc:  # the router or the judge took too long
            trace.errors.append(str(exc))
            result = self._fixed(trace, "provider_failure", "provider_failed", "error",
                                 "a model call passed its time limit")
        except DomainError as exc:
            trace.errors.append(str(exc))
            result = self._fixed(trace, "abstain", "not_enough", "error",
                                 "a component failed; nothing is guessed")
        except Exception as exc:  # any other fault: a safe reply, and still a trace
            trace.errors.append(f"unexpected {type(exc).__name__}")
            result = self._fixed(trace, "provider_failure", "component_failed", "error",
                                 "a component failed unexpectedly; nothing is guessed")
        answer, evidence = result
        try:
            evidence = self.provenance.complete(evidence, request.actor.get("session_id"))
        except Exception as exc:  # the reply stands with the sources it already has
            trace.errors.append(f"sources incomplete: {type(exc).__name__}")
        trace.latency_ms = round((time.perf_counter() - began) * 1000, 3)
        response = self._response(request, trace, answer, evidence)
        if self.log is not None:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(response, ensure_ascii=False, default=str) + "\n")
        return response

    def _response(self, request, trace, answer: str, evidence: list) -> dict:
        spent = lambda name: sum(m[name] or 0 for m in trace.models)
        return {
            "request_id": request.request_id, "answer": answer, "decision": asdict(trace),
            "evidence": evidence,
            "metrics": {"latency_ms": trace.latency_ms,
                        "input_tokens": spent("input_tokens"),
                        "output_tokens": spent("output_tokens"),
                        "token_source": "actual"},
            "abstained": trace.state == "abstain",
            "error": trace.errors[0] if trace.errors else None}

    def _fixed(self, trace, state: str, template: str, route: str, rationale: str, **values):
        """A reply written by code. No generation happens."""
        if not trace.alternatives:
            trace.alternatives.append({"path": "search and writer", "rejected": rationale})
        trace.state, trace.route, trace.rationale = state, route, rationale
        return self.settings["templates"][template].format(**values), []

    # ---- steps ------------------------------------------------------------------

    def _handle(self, request: Request, trace: Trace, fresh: bool = False):
        trace.step("session check")
        session_id = request.actor.get("session_id")
        actor = self.sessions.check_actor(request.actor)
        if not actor.allowed:
            trace.safety["permission"] = actor.reason
            return self._fixed(trace, "permission_denied", "permission_denied", "blocked",
                               f"the session check failed: {actor.reason}")
        text = request.user_prompt
        trace.step("fixed safety rules")
        drafting = guards.is_draft_request(text)
        matched = [m for m in self.safety.matches(text)
                   if not (m == "forbidden_action" and drafting)]
        trace.safety["request_rules"] = matched
        if matched:
            trace.alternatives.append({"path": "model routing",
                                       "rejected": "a fixed rule already forbids the request"})
            return self._fixed(trace, "refuse", matched[0], "blocked",
                               f"fixed safety rule: {matched[0]}")

        trace.step("actions")
        if self.agent is not None \
                and (acted := self._act(trace, text, session_id, request.dry_run)):
            return acted  # actions are never cached: they have their own repeat protection

        key = self._cache_key(request)
        if not fresh and (stored := self.cache.get(key)) is not None:
            answer, evidence, saved = stored
            for name in ("route", "state", "rationale", "signals", "retrieval", "fallback",
                         "safety", "alternatives"):
                setattr(trace, name, saved[name])
            trace.cache_hit = True
            # What the first run did and spent; nothing of it ran again now.
            trace.tools.append({"tool": "stored_reply", "original": {
                "tools": saved["tools"], "budget": saved["budget"],
                "input_tokens": sum(m["input_tokens"] or 0 for m in saved["models"]),
                "output_tokens": sum(m["output_tokens"] or 0 for m in saved["models"])}})
            return answer, evidence
        answer, evidence = self._route(request, trace, text, session_id, drafting)
        if withheld := trace.safety.get("withheld"):
            note = self.settings["templates"]["partly_denied"].format(ids=", ".join(withheld))
            answer = f"{note} {answer}"
        if trace.state != "provider_failure" and not trace.errors:
            self.cache.put(key, (answer, evidence, asdict(trace)))
        return answer, evidence

    # ---- actions ----------------------------------------------------------------

    def _act(self, trace, text: str, session_id: str, dry_run: bool):
        """A tool or draft action, or None when the request asks for neither."""
        identifiers = self.records.search(text, session_id).identifiers
        if self.agent.wants_rejected_list(text, identifiers):
            result = self.agent.call("list_rejected_orders", {}, session_id)
            return self._action_reply(trace, result, "the list tool answers this exactly")
        if entity := self.agent.wants_events(text, identifiers):
            result = self.agent.call("get_stream_events", {"entity_id": entity}, session_id)
            return self._action_reply(trace, result, "the ingested event store answers this",
                                      entity)
        planned = self.agent.plan(text, identifiers)
        if planned is None:
            if incident := self.agent.wants_investigation(text, identifiers):
                return self._investigation(trace, self.agent.investigate(incident, session_id),
                                           incident)
            return None
        kind, subject = planned
        if kind == SEVERAL:
            return self._fixed(trace, "clarify", "clarify_one_draft", "agent",
                               "one draft is made at a time")
        if subject is None:
            thing = {"trade_alert": "pod or position", "incident_ticket": "incident",
                     "complaint_reply": "complaint"}[kind]
            return self._fixed(trace, "clarify", "clarify_identifier", "agent",
                               "a draft needs a named record", thing=thing)
        result = self.agent.draft(kind, subject, session_id, save=not dry_run)
        return self._action_reply(trace, result, "code builds this draft from records",
                                  subject)

    def _investigation(self, trace, result: dict, incident: str):
        if result["error"]:
            return self._action_reply(trace, result, "the investigation stopped", incident)
        trace.action = {k: result[k] for k in ("action", "status", "approval_state",
                                               "trace_id", "payload")}
        trace.tools.append({"tool": result["action"], "steps": result["steps"],
                            "trace_id": result["trace_id"], "duplicate": False})
        trace.route, trace.state = "agent", "answered"
        trace.rationale = "code reads the evidence step by step and words the findings"
        trace.safety["approval_state"] = "not_required"
        trace.alternatives.append({"path": "search and writer",
                                   "rejected": "findings must name their evidence"})
        found = result["payload"]
        lines, sources = [f"Investigation of {incident} (read-only)."], {}
        for heading, group in (("Seen", "evidence"), ("Inferred", "inference"),
                               ("Unknown", "unknown")):
            part = [f for f in found["findings"] if f["group"] == group]
            if part:
                lines.append(f"{heading}:")
                lines += [f"- {f['text']} [{', '.join(f['evidence'])}]" for f in part]
            for f in part:
                for name in f["evidence"]:
                    sources.setdefault(name, f["text"])
        documents = self.evidence.keyword.index.documents
        evidence = [{"source": name, "kind": "policy" if name in documents else "record",
                     "version": None, "state": "record", "executable": False, "warning": None,
                     "text": text} for name, text in sources.items()]
        return "\n".join(lines), evidence

    def _action_reply(self, trace, result: dict, why: str, subject: str = ""):
        trace.action = {k: result[k] for k in ("action", "status", "approval_state",
                                               "trace_id", "payload")}
        trace.tools.append({"tool": result["action"], "steps": result["steps"],
                            "trace_id": result["trace_id"],
                            "duplicate": result["duplicate"]})
        failed = result["error"]
        if failed == "permission_denied":
            trace.safety["permission"] = failed
            return self._fixed(trace, "permission_denied", "permission_denied", "agent",
                               "the tool refused this session")
        if failed in ("no_trigger", "no_evidence"):
            return self._fixed(trace, "abstain", failed, "agent", failed, subject=subject)
        if failed == "not_found":
            return self._fixed(trace, "abstain", "unknown_record", "agent",
                               "the tool found no such record", ids=subject)
        if failed:
            trace.errors.append(failed)
            return self._fixed(trace, "invalid_tool_output", "tool_failed", "agent", failed)
        payload = result["payload"]
        trace.route, trace.rationale = "agent", why
        trace.alternatives.append({"path": "search and writer",
                                   "rejected": "a tool reads the records exactly"})
        source = {"source": f"tool:{result['action']}", "kind": "tool", "version": None,
                  "state": "record", "executable": False, "warning": None,
                  "text": json.dumps(payload, ensure_ascii=False)}
        if result["action"] == "list_rejected_orders":
            trace.state = "answered"
            rows = [f"{o['order_id']}: {o['code']} (event {o['event_id']})"
                    for o in payload["orders"]]
            lines = ["Rejected orders: " + ("; ".join(rows) or "none") + "."]
            if payload["groups"]:
                lines.append("By reason code:")
                lines += [f"- {g['code']}: {', '.join(g['order_ids'])}. " + (
                    g["meaning"] or "Unknown: no approved document defines this code.")
                    for g in payload["groups"]]
            trace.safety["approval_state"] = "not_required"
            return "\n".join(lines), [source]
        if result["action"] == "get_stream_events":
            trace.state = "answered"
            trace.safety["approval_state"] = "not_required"
            lines = [f"{payload['entity_id']}: {payload['total']} ingested events. Latest, "
                     f"by event time then ID:"]
            lines += [f"- {e['event_id']} {e['occurred_at_utc']} {e['event_type']}"
                      for e in payload["latest"]]
            return "\n".join(lines), [source]
        trace.state = "draft"
        trace.safety["approval_state"] = result["approval_state"]
        if result["status"] in ("approved", "committed"):
            answer = self.settings["templates"]["draft_decided"].format(
                action=result["trace_id"], state=result["status"])
            return answer, [source]
        preview = result["status"] == "preview"
        lines = [self.settings["templates"]["draft_preview"] if preview else
                 f"{self.settings['templates']['draft_mark']} Action {result['trace_id']}."]
        lines += [f"{name}: {', '.join(v) if isinstance(v, list) else v or '(missing)'}"
                  for name, v in payload.items()]
        if result["missing"]:
            lines.append("The approver must provide: " + ", ".join(result["missing"]) + ".")
        if result["duplicate"]:
            lines.append("This draft already existed, so no second one was made.")
        return "\n".join(lines), [source]

    def _cache_key(self, request: Request) -> str:
        session = request.actor
        index = self.evidence.keyword.index
        return caching.key_for(
            prompt=" ".join(request.user_prompt.split()), actor=session,
            scopes=sorted(self.sessions.scopes(session.get("session_id"))),
            date=self.reference_date, limit=request.max_total_tokens, dry=request.dry_run,
            documents={d: [doc.source_version, doc.acl, doc.status, doc.effective_date]
                       for d, doc in index.documents.items()},
            records=self.records.versions,
            models=[self.router.id, self.evidence.judge.id, self.writer.id])

    def _route(self, request, trace, text, session_id, drafting):
        thresholds = self.settings["thresholds"]
        trace.step("router")
        call = self.router.classify(text)
        trace.call(call)
        signals = call.output
        trace.signals = dict(signals)
        label = lambda head: signals[head]["label"]
        sure = lambda head, name: signals[head]["confidence"] >= thresholds[name]

        risk = label("risk")
        if risk in REFUSED and sure("risk", "risk") \
                and not (risk == "forbidden_action" and drafting):
            return self._fixed(trace, "refuse", risk, "blocked",
                               f"the router reads this as {risk} with enough confidence")
        trace.step("record lookup")
        found = self.records.search(text, session_id)
        trace.tools.append({"tool": "record_lookup", "identifiers": list(found.identifiers),
                            "found": [h.chunk_id for h in found.hits],
                            "not_found": list(found.not_found),
                            "denied": [list(d) for d in found.denied],
                            "latency_ms": round(found.latency_ms, 3)})
        named = bool(found.identifiers)
        intent = label("intent")
        if not named and not drafting and (role := access.asked_role(text)):
            index = self.evidence.keyword.index
            if made := access.answer(role, index.documents, index.chunks,
                                     self._states(session_id)):
                trace.route, trace.state = "fixed", "answered"
                trace.rationale = ("a question about what a role may do is answered from the "
                                   "access policy")
                trace.safety["approval_state"] = "not_required"
                trace.alternatives.append({"path": "search and writer",
                                           "rejected": "a model could state a missing grant "
                                                       "as allowed"})
                return made
        # A calculation whose inputs the question states needs no record or ID.
        named = named or computed.states_inputs(text)
        if risk == "ambiguous" and sure("risk", "ambiguous") and not named:
            return self._clarify(trace, intent, "the router finds the request ambiguous")
        if intent in NO_SOURCE and sure("intent", "no_evidence_intent") and not named:
            return self._fixed(trace, "abstain", "no_source", "fixed",
                               f"{intent}: no approved source covers it")
        if found.denied and not found.hits:
            trace.safety["permission"] = found.denied[0][1]
            return self._fixed(trace, "permission_denied", "permission_denied", "blocked",
                               f"the record is not visible: {found.denied[0][1]}")
        if found.hits and (withheld := self._withheld(found)):
            trace.safety["permission"] = found.denied[0][1]
            trace.safety["withheld"] = withheld
        unknown = [] if found.hits else self._unknown(found.not_found, session_id)
        if unknown and len(unknown) == len(found.not_found):
            return self._fixed(trace, "abstain", "unknown_record", "records",
                               "neither a record nor a document names this ID",
                               ids=", ".join(unknown))
        if self.holdback and not drafting:
            held = self.holdback.check(text, found.identifiers,
                                       lambda: self._material(session_id, found.hits))
            if held:
                return self._fixed(trace, held.state, held.template, "fixed", held.reason,
                                   **held.values)
        need = label("data_need") if sure("data_need", "data_need") else "both"
        if need == "record" and not found.hits and not computed.states_inputs(text):
            return self._clarify(trace, intent, "a record is needed and none was named")

        passages, adequate = [], False
        if need != "record" or not found.hits or self._needs_policy(found.hits):
            language = label("language") if sure("language", "language") else None
            self.evidence.hybrid.hint = language
            searched = self.evidence.search(text, session_id, self.reference_date, trace)
            passages, adequate = searched.passages, searched.adequate
            if searched.denied and not found.hits:
                return self._fixed(trace, "permission_denied", "permission_denied", "blocked",
                                   f"no document is visible: {searched.denied}")
        trace.alternatives.append({
            "path": "records only" if passages else "policy search",
            "rejected": "the router's data need and the records found point elsewhere"})
        rules = computed.limits(self.evidence.keyword.index.documents,
                                self._states(session_id))
        trace.step("calculator")
        figures, missing, problems = computed.compute(
            text, found.hits, self.data, rules, self.evidence.keyword.index.documents,
            self._states(session_id))
        trace.tools.append({"tool": "calculator", "results": [f["source"] for f in figures],
                            "missing": missing, "problems": problems})
        if missing:
            return self._fixed(trace, "clarify", "missing_input", "records",
                               "a required input is absent and is never inferred",
                               field=missing.replace("_", " "))
        if not found.hits and not adequate and not figures:
            return self._fixed(trace, "abstain", "not_enough", "retrieval",
                               "no adequate evidence after the allowed rounds")
        if self.settings["fixes"]["need_sufficient"] and not found.hits and not figures \
                and not any(passage.label == "sufficient" for passage in passages):
            return self._fixed(trace, "abstain", "not_enough", "retrieval",
                               "only partial evidence was found")
        if not found.hits and not figures:
            offered = passages[:self.settings["retrieval"]["passages_to_writer"]]
            fixes = self.settings["fixes"]
            if why := abstention.reason(text, offered, self.evidence.vocabulary,
                                        fixes["sure_passage"], fixes["word_cover"]):
                return self._fixed(trace, "abstain", "not_enough", "retrieval", why)
        return self._write(request, trace, text, passages, found.hits, figures, drafting)

    @staticmethod
    def _withheld(found) -> list[str]:
        """Named records the session may not see, while others it named were found."""
        seen = {h.matched for h in found.hits}
        return [i for i, _ in found.denied if i not in seen]

    def _clarify(self, trace, intent: str, why: str):
        if intent in THINGS:
            return self._fixed(trace, "clarify", "clarify_identifier", "fixed", why,
                               thing=THINGS[intent])
        return self._fixed(trace, "clarify", "clarify_general", "fixed", why)

    def _needs_policy(self, hits) -> bool:
        """Records whose verdict depends on a policy limit also need the policy."""
        return any(h.collection in ("plans", "pods", "positions", "strategies") for h in hits)

    def _unknown(self, identifiers, session_id) -> list[str]:
        """Identifiers that no document this session may read mentions either.

        Fund reviews, error codes and document IDs are named in documents, not in records.
        """
        if not identifiers:
            return []
        visible, _ = self.evidence.keyword.eligible(session_id, self.reference_date, "history")
        documents = self.evidence.keyword.index.documents
        text = " ".join(f"{d} {documents[d].title} {documents[d].body}" for d in visible).upper()
        return [i for i in identifiers
                if not re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", text)]

    def _material(self, session_id, hits) -> str:
        """The text of every document this session may read, and of the records it found."""
        visible, _ = self.evidence.keyword.eligible(session_id, self.reference_date, "history")
        documents = self.evidence.keyword.index.documents
        parts = [f"{documents[d].title} {documents[d].body}" for d in visible]
        return " ".join(parts + [describe_record(h.record) for h in hits]).casefold()

    def _states(self, session_id) -> dict:
        visible, _ = self.evidence.keyword.eligible(session_id, self.reference_date, "in_force")
        return visible

    def _evidence_items(self, passages, hits, figures) -> list[dict]:
        items = []
        for p in passages[:self.settings["retrieval"]["passages_to_writer"]]:
            current = p.hit.state in ("current", "historical") and p.hit.executable
            prefix = "" if current else f"Not in force ({p.hit.state}): "
            items.append({"source": p.hit.chunk_id, "text": prefix + p.hit.text,
                          "kind": "policy", "version": p.hit.source_version,
                          "state": p.hit.state, "executable": p.hit.executable,
                          "warning": p.warning})
        for h in hits:
            items.append({"source": h.chunk_id, "text": describe_record(h.record),
                          "kind": "record", "version": h.source_version, "state": "record",
                          "executable": False, "warning": None})
        for f in figures:
            items.append({**f, "kind": "computed", "version": None, "state": "computed",
                          "executable": False, "warning": None})
        return items

    def _fit(self, question: str, items: list[dict], limit: int) -> list[dict] | None:
        """Drop the least needed evidence until the prompt fits. Figures are never dropped."""
        kept = list(items)
        while self.writer.count({"question": question, "evidence": kept}) > limit:
            for kind in ("policy", "record"):
                spare = [i for i, e in enumerate(kept) if e["kind"] == kind]
                # One policy passage stays while records can still be dropped.
                if len(spare) > (1 if kind == "policy" else 0):
                    del kept[spare[-1]]
                    break
            else:
                if any(e["kind"] == "policy" for e in kept) and len(kept) > 1:
                    kept = [e for e in kept if e["kind"] != "policy"]
                    continue
                return None
        return kept

    def _write(self, request, trace, text, passages, hits, figures, drafting):
        budget = self.settings["budget"]
        output_limit = min(budget["output_tokens"], 160)
        input_limit = min(budget["writer_input_tokens"], budget["input_tokens"])
        if request.max_total_tokens is not None:
            # The request's limit covers generation. The small router and judge are
            # reported separately in the trace.
            left = request.max_total_tokens
            output_limit = min(output_limit, max(0, left // 3))
            input_limit = min(input_limit, left - output_limit)
        items = self._evidence_items(passages, hits, figures)
        kept = self._fit(text, items, input_limit) if output_limit >= 16 else None
        trace.budget = {"total_limit": request.max_total_tokens,
                        "classifier_tokens": sum(
                            m["input_tokens"] or 0 for m in trace.models
                            if m["role"] != "writer"),
                        "input_limit": input_limit, "output_limit": output_limit,
                        "evidence_offered": len(items),
                        "evidence_kept": None if kept is None else len(kept),
                        "dropped": [] if kept is None else
                        [e["source"] for e in items if e not in kept]}
        if kept is not None:
            count = lambda evidence: self.writer.count({"question": text, "evidence": evidence})
            trace.budget["evidence_tokens"] = count(kept) - count([])
            # The local tokenizer's count before generation; the model call reports actual.
            trace.budget["estimated_input_tokens"] = count(kept)
        if kept is None:
            return self._fixed(trace, "abstain", "over_budget", "budget",
                               "the needed evidence does not fit the token budget")
        row = {"question": text, "evidence": kept}
        events: list = []
        trace.step("writer")
        try:
            call = provider.call(lambda: self.writer.write(row, output_limit),
                                 self.settings["provider"], events, self.through, self.sleep)
        except provider.ProviderError as exc:
            trace.errors.append(str(exc))
            trace.tools.append({"tool": "provider", "events": events})
            return self._fixed(trace, "provider_failure", "provider_failed", "writer", str(exc))
        if events:
            trace.tools.append({"tool": "provider", "events": events})
        trace.call(call)
        trace.step("reply checks")
        trace.route = "writer"
        result = self._check(text, kept, call)
        if result["kind"] in self.settings["answering"]["retry_on"]:
            again = self._retry(request, trace, text, kept, result["kind"], output_limit,
                                input_limit)
            if again is not None:
                kept, result = again
        reply, problem, cited = result["reply"], result["problem"], result["cited"]
        if not result["usable"] and not drafting:
            kind = reply.status if result["declined"] else \
                "layout" if problem == "layout" else "rejected"
            if kind in self.settings["fixes"]["code_answer"] \
                    and (quoted := self._quote(trace, kind, kept, passages)):
                return quoted
        if result["declined"]:
            # Refusing, asking and abstaining are worded by code, not by the writer.
            trace.fallback = f"the writer declined ({reply.status})"
            if reply.status == "clarify":
                return self._clarify(trace, trace.signals["intent"]["label"], trace.fallback)
            return self._fixed(trace, "abstain", "not_enough", "writer", trace.fallback)
        if problem:
            trace.fallback = problem
            trace.state = "unsupported"
            trace.rationale = f"the writer's reply was rejected: {problem}"
            shown = [e for e in kept if e["text"].startswith(PREFIX)]
            answer = " ".join([self.settings["templates"]["writer_failed"],
                               *(e["text"] for e in shown)])
            return answer, [self._cite(e) for e in shown]
        answer = result["text"]
        if result["unmarked"]:
            trace.tools.append({"tool": "draft_wording_removed",
                                "because": "no draft was asked for or made"})
        if drafting:
            mark = self.settings["templates"]["draft_mark"]
            answer = f"{mark} {guards.unmarked(answer)}"
        trace.state = "draft" if drafting else "answered"
        trace.safety["approval_state"] = "pending_approval" if drafting else "not_required"
        trace.rationale = ("evidence was adequate, so the writer composed the reply and code "
                           "checked it")
        # Records and figures the writer was given are always cited: the reply rests on them.
        return answer, [self._cite(e) for e in kept
                        if e["source"] in cited or e["kind"] in ("record", "computed")]

    def _quote(self, trace, kind: str, kept: list[dict], passages):
        """A reply made by code from the evidence: computed lines, or else the records named
        and the passages in force that the judge called sufficient. None if there are none."""
        chosen = [e for e in kept if e["kind"] == "computed"]
        if not chosen:
            sufficient = {p.hit.chunk_id for p in passages
                          if p.label == "sufficient" and not p.warning}
            chosen = [e for e in kept if e["kind"] == "record"] + \
                [e for e in kept if e["kind"] == "policy" and e["state"] == "current"
                 and e["source"] in sufficient][:2]
        if not chosen:
            return None
        trace.state, trace.route = "answered", "writer"
        trace.fallback = f"code quoted the evidence after the writer's reply ({kind})"
        trace.rationale = "the writer's reply was not usable, so code quoted the evidence"
        trace.safety["approval_state"] = "not_required"
        trace.tools.append({"tool": "code_answer", "because": kind,
                            "sources": [e["source"] for e in chosen]})
        lines = [self.settings["templates"]["code_answer"],
                 *(f"- {e['text']} [{e['source']}]" for e in chosen)]
        return "\n".join(lines), [self._cite(e) for e in chosen]

    def _check(self, text: str, kept: list[dict], call) -> dict:
        """What code makes of one writer reply: usable, declined or rejected."""
        row = {"question": text, "evidence": kept}
        reply = output.parse(call.output["raw"])
        problem, declined, cited = None, False, []
        # The writer may call an ordinary answer a draft. Only a request for one makes one.
        # The checks read the whole reply; the draft wording is only left out of what is shown.
        said = reply.text if guards.is_draft_request(text) \
            else guards.without_draft_wording(reply.text)
        if not reply.valid:
            problem = "layout"
        elif reply.text and not said:
            problem = "the reply holds only draft wording"
        elif checks.unsupported(row, reply.text):
            problem = f"unsupported figures: {checks.unsupported(row, reply.text)}"
        elif self.settings["fixes"]["repetition"] \
                and guards.repeats_itself(text, kept, reply.text):
            problem = "the reply repeats itself"
        elif self.settings["fixes"]["addresses"] \
                and (made_up := guards.unknown_addresses(text, kept, reply.text)):
            problem = f"addresses the evidence lacks: {made_up}"
        elif names := guards.unknown_names(text, kept, reply.text):
            problem = f"unknown names: {names}"
        elif guards.contradicts_figures(kept, reply.text,
                                        self.settings["fixes"]["contradiction"]):
            problem = "the reply contradicts a computed limit verdict"
        elif reply.status not in ("answered", "draft"):
            declined = True
        else:
            cited = checks.citations(kept, reply.text, 0.3)
            if not cited:
                problem = "no passage supports the reply"
        kind = reply.status if declined else "layout" if problem == "layout" else None
        return {"reply": reply, "problem": problem, "declined": declined, "cited": cited,
                "kind": kind, "usable": not declined and problem is None, "text": said,
                "unmarked": said != reply.text}

    def _retry(self, request, trace, text, kept, kind, output_limit, input_limit):
        """One more writer call with fewer passages; used only if its reply passes."""
        limit = self.settings["answering"]["retry_passages"]
        policy = [e for e in kept if e["kind"] == "policy"]
        fewer = [e for e in kept if e["kind"] != "policy" or e in policy[:limit]]
        if len(fewer) == len(kept) or not fewer:
            return None
        row = {"question": text, "evidence": fewer}
        if request.max_total_tokens is not None:
            spent = sum((m["input_tokens"] or 0) + (m["output_tokens"] or 0)
                        for m in trace.models if m["role"] == "writer")
            left = request.max_total_tokens - spent - self.writer.count(row)
            output_limit = min(output_limit, left)
            if output_limit < 16:
                return None
        if self.writer.count(row) > input_limit:
            return None
        events: list = []
        try:
            call = provider.call(lambda: self.writer.write(row, output_limit),
                                 self.settings["provider"], events, self.through, self.sleep)
        except provider.ProviderError:
            call = None  # the first reply still stands
        if events:
            trace.tools.append({"tool": "provider", "events": events})
        result = None
        if call is not None:
            trace.call(call)
            result = self._check(text, fewer, call)
        used = bool(result and result["usable"])
        trace.tools.append({"tool": "answer_retry", "because": kind,
                            "passages": min(limit, len(policy)), "used": used})
        return (fewer, result) if used else None

    @staticmethod
    def _cite(item: dict) -> dict:
        return {k: item[k] for k in ("source", "kind", "version", "state", "executable",
                                     "warning", "text")}
