"""Assemble the engine from the project's files, and answer one request.

    uv run python -m copilot.engine.build --session S-ADV "your question"
"""

import argparse
import json
import sys
import uuid

from copilot import paths
from copilot.config import load_settings
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.domain.dataset import load_dataset
from copilot.domain.errors import DomainError
from copilot.domain.safety import load_passage_rules, load_request_rules
from copilot.engine.engine import Engine
from copilot.engine.evidence import Evidence, HintedRetriever
from copilot.engine.settings import load_runtime

TRACE_LOG = paths.ARTIFACTS_DIR / "traces" / "requests.jsonl"


class Parts:
    """Everything loaded once: both embedders and the three trained models."""

    def __init__(self, settings: dict | None = None):
        project = load_settings()
        from copilot.runtime import cap_threads, set_seed

        cap_threads(project.threads)
        set_seed(project.seed)
        from copilot.engine.models import Judge, Router, WriterModel
        from copilot.registry import load_registry
        from copilot.retrieval.embed import TransformerEmbedder
        from copilot.retrieval.index import Index, stamp
        from copilot.retrieval.language import load_words
        from copilot.retrieval.lookup import RecordRetriever
        from copilot.retrieval.retrievers import KeywordRetriever
        from copilot.retrieval.settings import load_retrieval_settings

        self.settings = settings or load_runtime()
        self.project = project
        self.sessions = SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
        retrieval, registry = load_retrieval_settings(), load_registry()
        self.index_stamp = stamp()
        self.index = Index()
        self.keyword = KeywordRetriever(self.index, self.sessions)
        embedders = [TransformerEmbedder(registry.embedder(slot), retrieval.max_tokens,
                                         retrieval.batch_size) for slot in ("default", "hinglish")]
        for embedder in embedders:
            embedder.encode(["warm up"], "query")  # loaded at start, not on a first request
        self.hybrid = HintedRetriever(self.index, self.sessions, *embedders, load_words(),
                                      retrieval.hinglish_min_words, retrieval.rrf_k)
        self.data = load_dataset()
        self.records = RecordRetriever(self.data, self.sessions)
        self.router = Router(self.settings)
        self.judge = Judge(self.settings)
        self.writer = WriterModel(self.settings)
        self.safety = load_request_rules()
        self.passage_rules = load_passage_rules()

    def engine(self, log=TRACE_LOG, **options) -> Engine:
        evidence = Evidence(self.keyword, self.hybrid, self.judge, self.passage_rules,
                            self.settings["retrieval"], self.settings["rewrite"])
        options.setdefault("agent", self.new_agent())
        engine = Engine(self.settings, self.sessions, self.router, evidence, self.writer,
                        self.records, self.data, self.safety, self.project.reference_date,
                        log, **options)
        engine.refresh = lambda: self.refresh(engine)
        return engine

    def refresh(self, engine) -> bool:
        """Load the index again if it was updated while this program was running. A half
        written or stale index is left alone, and the one in memory keeps serving."""
        from copilot.retrieval.index import Index, stamp

        if (found := stamp()) == self.index_stamp:
            return False
        try:
            fresh = Index()
        except DomainError:
            return False
        engine.evidence.use(fresh)
        if engine.agent is not None:
            engine.agent.tools.documents = fresh.documents
        self.index, self.index_stamp = fresh, found
        return True

    def new_agent(self, store=None):
        from copilot.agent.build import build_agent

        return build_agent(store, self.sessions, self.data)

    def actor(self, session_id: str) -> dict:
        """The actor block for a known session, for local use only."""
        session = self.sessions.record(session_id)
        return {"session_id": session_id, "role": session.role, "tenant_id": session.tenant}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("prompt")
    parser.add_argument("--session", default="S-ADV")
    parser.add_argument("--full", action="store_true", help="print the whole response")
    parser.add_argument("--save", action="store_true",
                        help="save a draft for approval; without this it is only shown")
    args = parser.parse_args(argv)
    try:
        parts = Parts()
        response = parts.engine().handle({
            "request_id": uuid.uuid4().hex[:12], "user_prompt": args.prompt,
            "actor": parts.actor(args.session), "dry_run": not args.save})
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    if args.full:
        print(json.dumps(response, indent=2, ensure_ascii=False, default=str))
        return 0
    decision = response["decision"]
    print(f"[{decision['state']}] {response['answer']}")
    print(f"why: {decision['rationale']}")
    print(f"sources: {', '.join(e['source'] for e in response['evidence']) or 'none'}")
    print(f"{response['metrics']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
