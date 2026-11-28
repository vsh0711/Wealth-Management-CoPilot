"""The selection rule, used both for base models and for checkpoints."""


def rank(results: list[dict], tie_margin: float) -> dict:
    """Highest score wins; within `tie_margin` of it, the lowest median latency wins."""
    if not results:
        raise ValueError("nothing to choose from")
    ordered = sorted(results, key=lambda r: (-r["score"], r["latency"]["p50_ms"]))
    best = ordered[0]["score"]
    # A tiny allowance so that a gap of exactly the margin counts as within it.
    close = [r for r in ordered if best - r["score"] <= tie_margin + 1e-9]
    winner = min(close, key=lambda r: (r["latency"]["p50_ms"], -r["score"]))
    table = [{"model": r["model"], "checkpoint": r["checkpoint"], "score": r["score"],
              "p50_ms": r["latency"]["p50_ms"], "p95_ms": r["latency"]["p95_ms"],
              "model_bytes": r["model_bytes"], "within_margin": r in close} for r in ordered]
    if len(close) == 1:
        reason = f"highest score, more than {tie_margin} ahead of the next"
    elif winner is ordered[0]:
        reason = f"highest score and fastest of {len(close)} within {tie_margin}"
    else:
        reason = (f"fastest of {len(close)} within {tie_margin} of the best score "
                  f"({winner['score']} against {best})")
    return {"winner": winner["model"], "checkpoint": winner["checkpoint"], "reason": reason,
            "tie_margin": tie_margin, "ranking": table}
