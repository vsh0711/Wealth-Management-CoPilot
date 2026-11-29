"""Each batch item keeps the full log of its request."""

from copilot.ingest import batch

LOGGED = ("route", "state", "rationale", "alternatives", "signals", "retrieval", "tools",
          "models", "budget", "fallback", "errors", "latency_ms")


def test_a_batch_item_keeps_every_logged_field():
    import asyncio

    class Query:
        request_id, user_prompt, tenant_id = "B-1", "question", "T-01"

    class Source:
        async def fetch(self, _):
            return None

    class Engine:
        def handle(self, body, fresh=False):
            return {"request_id": body["request_id"], "answer": "a", "evidence": [],
                    "metrics": {"latency_ms": 1.0},
                    "decision": {**{k: None for k in LOGGED}, "route": "fixed",
                                 "state": "abstain", "models": []}}

    from concurrent.futures import ThreadPoolExecutor

    settings = {"item_timeout_seconds": 5, "total_timeout_seconds": 5, "retries": 0,
                "backoff_seconds": 0}
    with ThreadPoolExecutor(1) as executor:
        items = asyncio.run(batch.run_batch([Query()], Engine(), lambda s: {}, Source(),
                                            executor, settings, 1))
    assert set(LOGGED) <= set(items[0]["decision"]) and items[0]["metrics"]
