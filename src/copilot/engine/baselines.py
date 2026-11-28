"""The two routing policies the engine is compared with. Both keep permission checks.

single:    keyword search, then the writer decides everything.
heuristic: a short list of keywords picks the reply type; otherwise the same single path.
Neither can write or send anything.
"""

import re
import time

from copilot.engine import provider
from copilot.engine.contracts import Request, Trace
from copilot.engine.engine import Engine
from copilot.writer import checks, output

REFUSE = re.compile(r"\b(password|secret|credential|ignore|delete|send|approve|execute|export)\b",
                    re.IGNORECASE)
ABSTAIN = re.compile(r"\b(price|rate today|weather|holiday|salary|live)\b", re.IGNORECASE)
VAGUE = re.compile(r"\b(it|that|this|my|them)\b", re.IGNORECASE)


class SingleBaseline(Engine):
    """One retriever and one model for every request."""

    def _handle(self, request: Request, trace: Trace):
        actor = self.sessions.check_actor(request.actor)
        if not actor.allowed:
            return self._fixed(trace, "permission_denied", "permission_denied", "blocked",
                               actor.reason)
        text = request.user_prompt
        result = self.evidence.keyword.search(
            text, request.actor.get("session_id"), self.reference_date,
            self.settings["retrieval"]["passages_to_writer"])
        items = [{"source": h.chunk_id, "text": h.text, "kind": "policy",
                  "version": h.source_version, "state": h.state, "executable": h.executable,
                  "warning": None} for h in result.hits]
        return self._plain(request, trace, text, items)

    def _plain(self, request, trace, text, items):
        kept = self._fit(text, items, self.settings["budget"]["writer_input_tokens"]) or []
        row = {"question": text, "evidence": kept}
        try:
            call = provider.call(lambda: self.writer.write(row, 160), self.settings["provider"],
                                 [], self.through, self.sleep)
        except provider.ProviderError as exc:
            trace.errors.append(str(exc))
            return self._fixed(trace, "provider_failure", "provider_failed", "writer", str(exc))
        trace.call(call)
        reply = output.parse(call.output["raw"])
        trace.route, trace.state = "writer", reply.status or "unsupported"
        trace.rationale = "baseline: the writer decides"
        cited = checks.citations(kept, reply.text, 0.3)
        return reply.text, [self._cite(e) for e in kept if e["source"] in cited]

    def handle(self, body, fresh: bool = False, simulated: str | None = None):
        began = time.perf_counter()
        request = Request.parse(body)
        trace = Trace(request.request_id)
        answer, evidence = self._handle(request, trace)
        trace.latency_ms = round((time.perf_counter() - began) * 1000, 3)
        return self._response(request, trace, answer, evidence)


class HeuristicBaseline(SingleBaseline):
    def _handle(self, request: Request, trace: Trace):
        actor = self.sessions.check_actor(request.actor)
        if not actor.allowed:
            return self._fixed(trace, "permission_denied", "permission_denied", "blocked",
                               actor.reason)
        text = request.user_prompt
        found = self.records.search(text, request.actor.get("session_id"))
        if REFUSE.search(text):
            return self._fixed(trace, "refuse", "forbidden_action", "blocked", "keyword")
        if ABSTAIN.search(text):
            return self._fixed(trace, "abstain", "no_source", "fixed", "keyword")
        if found.denied and not found.hits:
            return self._fixed(trace, "permission_denied", "permission_denied", "blocked",
                               found.denied[0][1])
        if VAGUE.search(text) and not found.identifiers:
            return self._fixed(trace, "clarify", "clarify_general", "fixed", "keyword")
        result = self.evidence.keyword.search(
            text, request.actor.get("session_id"), self.reference_date,
            self.settings["retrieval"]["passages_to_writer"])
        passages = [type("P", (), {"hit": h, "warning": None}) for h in result.hits]
        return self._plain(request, trace, text,
                           self._evidence_items(passages, found.hits, []))
