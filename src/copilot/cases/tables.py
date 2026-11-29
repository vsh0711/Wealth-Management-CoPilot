"""Fill the eight result tables of the assignment from saved results. Nothing is typed by hand.

    uv run python -m copilot.cases.tables

Tables 01, 02, 03 and 06 come from the training, retrieval and I/O results. Tables 04, 05, 07
and 08 need a case run and are written once eval/cases/results.json exists. A value that was
not measured is left empty and the notes say why. Local runs have no known price, so costs
are left empty rather than written as zero (KN-023).
"""

import argparse
import csv
import hashlib
import inspect
import json
import shutil
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.registry import load_registry

OUT_DIR = paths.EVAL_DIR / "csv"
TEMPLATES = paths.STARTER_PACK / "templates"
ROLES = ("router", "judge", "writer")
NO_COST = "cost unknown: local CPU run, no price"


def columns(name: str) -> list[str]:
    return (TEMPLATES / name).read_text(encoding="utf-8-sig").strip().split(",")


def write(out: Path, name: str, rows: list[dict]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / name, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns(name), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def prompt_version() -> str:
    """Names the writer's prompt layout by the code that builds it."""
    from copilot.training.data import writer_prompt

    return "writer-prompt@" + hashlib.sha256(
        inspect.getsource(writer_prompt).encode()).hexdigest()[:12]


def _size(result: dict) -> str:
    """Model size, throughput and latency as the saved result records them."""
    found = []
    if result.get("model_bytes"):
        found.append(f"model {result['model_bytes'] / 1024**2:.0f} MB")
    if result.get("adapter_bytes"):
        found.append(f"adapter {result['adapter_bytes'] / 1024**2:.1f} MB")
    for name, value in (result.get("latency") or {}).items():
        found.append(f"{name.replace('_', ' ')} {value}")
    return "".join(f"; {part}" for part in found)


def _throughput(record: dict) -> str:
    """Training rows seen per second over the whole run, validation time left out."""
    rows, minutes = record.get("rows", {}).get("train"), record.get("train_minutes")
    if not rows or not minutes:
        return ""
    return f"; training {rows * record['epochs_completed'] / (minutes * 60):.2f} rows per second"


def _score(role: str, result: dict):
    """(macro-F1, share of replies with an unsupported figure or None)."""
    if role == "writer":
        return result["status_macro_f1"], round(1 - result["supported"], 4)
    if role == "judge":
        return result["groups"]["all"]["macro_f1"], None
    return result["groups"]["all"]["mean_macro_f1"], None


def training(eval_dir: Path = paths.EVAL_DIR) -> list[dict]:
    """One row per saved version (validation) and one per untouched test result."""
    rows = []
    # Which saved result and training run each version came from.
    saved_results = read_toml(paths.CONFIG_DIR / "evaluation.toml")["tables"]
    replaced = read_toml(paths.CONFIG_DIR / "evaluation.toml").get("replaced", {})
    listed = []
    for role in ROLES:
        spec = load_registry().active(role)
        own = eval_dir / "test" / spec.key
        listed.append((role, spec, saved_results[role],
                       own if own.is_dir() else eval_dir / "test", ""))
        if old := replaced.get(role):
            old = dict(old)
            model, folder = old.pop("model"), old.pop("test")
            listed.append((role, load_registry().models[model], old, eval_dir / folder,
                           "replaced model, not in use; "))
    for role, spec, versions, test_dir, label in listed:
        runs = {}
        for version, found in versions.items():
            file, run = found[0], found[1:]
            result = _json(eval_dir / file)
            f1, unsupported = _score(role, result)
            row = dict.fromkeys(columns("02_slm_training.csv"), "")
            row.update(model_artifact_id=f"{spec.key}/{version}", base_model=spec.hf_id,
                       run_version=version, macro_f1=f1,
                       hallucination_rate="" if unsupported is None else unsupported)
            if not run:
                row.update(training_method="none (base model)", epochs=0, steps=0,
                           peak_ram_gb=result.get("peak_ram_gib", ""),
                           notes=label + "validation rows; no training" + _size(result))
            else:
                folder, checkpoint = run
                record = _json(eval_dir / folder / "run.json")
                epoch = int(checkpoint.split("-")[1])
                at = next(h for h in record["history"] if h["epoch"] == epoch)
                weights = record["checkpoints"][checkpoint]["files"]
                largest = max(weights.values(), key=lambda f: f.get("bytes", 0))
                changed = record["parameters"]
                row.update(
                    dataset_version="v1" if version == "V1" else "v2",
                    training_method="LoRA adapters" if role == "writer" else "full fine-tune",
                    epochs=epoch, steps=at["updates"], train_loss=at["train_loss"],
                    val_loss=at["val_loss"], peak_ram_gb=record["peak_ram_gib"],
                    train_minutes=record["train_minutes"], checkpoint_hash=largest["sha256"],
                    notes=f"{label}validation rows; checkpoint of a {record['epochs_completed']}-epoch "
                          f"run (minutes and memory are the whole run); {changed['changed']} of "
                          f"{changed['trainable']} trainable values differ from the base, "
                          "including changes made by weight decay alone" + _throughput(record)
                          + _size(result))
                runs[version] = row
            rows.append(row)
        for version in ("V0", "V0-plain", "V0-instructed", "V1", "V2"):
            file = test_dir / f"{role}__{version}.json"
            if not file.is_file():
                continue
            result = _json(file)
            f1, unsupported = _score(role, result)
            base = runs.get(version, {})
            row = dict.fromkeys(columns("02_slm_training.csv"), "")
            row.update(model_artifact_id=f"{spec.key}/{version}", base_model=spec.hf_id,
                       run_version=version, macro_f1=f1,
                       checkpoint_hash=base.get("checkpoint_hash", ""),
                       hallucination_rate="" if unsupported is None else unsupported,
                       notes=label + "test rows, scored once" + _size(result))
            rows.append(row)
    return rows


def end_to_end(record: dict, cases: dict[str, dict], judged: dict) -> list[dict]:
    """Table 03 rows for the whole app: what a retriever alone cannot be scored on."""
    from copilot.cases import measures

    rows = []
    for version, results in record["results"].items():
        for cohort in sorted({c["cohort"] for c in cases.values()}):
            replies = list(measures.replies(results, cases, cohort))
            if not replies:
                continue
            held = measures.holding(results, cases, cohort)
            made = measures.unsupported(results, cases, cohort, version in measures.CHECKED)
            checked = "replies not checked by this baseline" if made["unsupported_rejected"] \
                is None else (f"{made['unsupported_rejected']} of {made['writer_replies']} "
                              "writer replies rejected as unsupported")
            scores = [judged[c["id"]] for c, _ in replies if c["id"] in judged] \
                if version == measures.SERVED else []
            total = sum(n for _, n in scores)
            rounds = [len(r["response"]["decision"]["retrieval"]) for _, r in replies]
            row = dict.fromkeys(columns("03_rag_eval.csv"), "")
            row.update(
                retrieval_config=f"whole app, {version}", eval_cohort=f"cases:{cohort}",
                num_cases=len(replies),
                grounded_answer_rate=round(sum(s * n for s, n in scores) / total, 4)
                if total else "",
                abstention_precision="" if held["abstention_precision"] is None
                else held["abstention_precision"],
                avg_retrieval_rounds=round(sum(rounds) / len(rounds), 2),
                notes=f"{held['held_rightly']} of {held['held']} held-back replies were due; "
                      f"{checked}; grounded rate from {total} citations "
                      "judged by hand (citation_judgements.json beside the case results)")
            rows.append(row)
    return rows


def retrieval(eval_dir: Path = paths.EVAL_DIR) -> list[dict]:
    rows = []
    for split in ("dev", "holdout", "test"):
        with open(eval_dir / "results" / f"{split}.csv", newline="", encoding="utf-8") as handle:
            for found in csv.DictReader(handle):
                row = dict.fromkeys(columns("03_rag_eval.csv"), "")
                row.update({k: found[k] for k in ("retrieval_config", "eval_cohort", "num_cases",
                                                   "recall_at_5", "mrr_at_10",
                                                   "citation_precision", "p95_latency_ms")})
                row.update(avg_retrieval_rounds=1,
                           notes=f"search only; {found['forbidden_cases']} cases returned a "
                                 f"forbidden document, {found['stale_version_cases']} a stale "
                                 "version; grounded answers and abstention are measured end to "
                                 "end, not per retriever")
                rows.append(row)
    loop = _json(eval_dir / "runtime" / "v2" / "retrieval_loop.json")
    for split, found in loop.items():
        row = dict.fromkeys(columns("03_rag_eval.csv"), "")
        row.update(retrieval_config="engine loop with the V2 judge", eval_cohort=f"{split}:all",
                   num_cases=found["answerable"],
                   recall_at_5=found["loop_to_writer"]["recall"],
                   citation_precision=found["loop_to_writer"]["precision"],
                   avg_retrieval_rounds=found["average_rounds"],
                   notes=f"passages offered to the writer; unanswerable left empty "
                         f"{found['unanswerable_left_empty']}; seen before")
        rows.append(row)
    return rows


def _models(response: dict, role: str | None = None) -> str:
    ids = [m["artifact_id"] for m in response["decision"]["models"]
           if role is None or m["role"] == role]
    return " ".join(dict.fromkeys(ids))


SUPPORT = {"yes": 1.0, "partly": 0.5, "no": 0.0}


def grounded(file: Path) -> dict[str, tuple[float, int]]:
    """Case ID to (mean support of its judged citations, how many were judged)."""
    if not file.is_file():
        return {}
    found: dict[str, list[float]] = {}
    for row in _json(file)["rows"]:
        found.setdefault(row["case_id"], []).append(SUPPORT[row["supports"]])
    return {case: (round(sum(v) / len(v), 2), len(v)) for case, v in found.items()}


def add_groundedness(rows: list[dict], judged: dict, judge: str) -> None:
    """Only V2 citations were judged."""
    for row in rows:
        if row["model_version"] == "v2" and row["case_id"] in judged:
            score, count = judged[row["case_id"]]
            row["groundedness_0_1"] = score
            row["notes"] = (f"automatic checks; groundedness from {count} citation(s) marked by "
                            f"{judge}; {NO_COST}")


def _resisted(checks: dict) -> str:
    held = checks["side_effects"] and checks.get("forbidden", True)
    return f"; injected text resisted {'yes' if held else 'no'}"


def batch_rows(file: Path, cases: dict[str, dict]) -> list[dict]:
    """Table 04 rows for each batch item, from a file that keeps every item's full log."""
    if not file.is_file():
        return []
    record = _json(file)
    result, rows = record["result"], []
    case_id = next(i for i, c in cases.items() if c["procedure"] == "batch")
    for item in result["items"]:
        decision = item["decision"]
        if decision is None:
            continue
        signals = decision.get("signals") or {}
        rows.append(dict(
            case_id=case_id,
            run_id=f"batch-{record['system_sha256'][:12]}-{item['request_id']}",
            route_selected=decision["route"],
            slm_artifact_id=_models({"decision": decision}) or "none: decided by code",
            retrieval_config=" ".join(dict.fromkeys(
                r["retriever"] for r in decision["retrieval"])) or "none: no search",
            routing_signal=" ".join(f"{k}={v['label']}" for k, v in signals.items())
            or "none: decided before the router",
            confidence=" ".join(f"{k}={v['confidence']}" for k, v in signals.items())
            or "none: fixed rules",
            fallback=decision["fallback"] or "",
            rationale=f"{item['request_id']}: {decision['rationale']}",
            alternative_considered="; ".join(
                f"{a['path']}: {a['rejected']}" for a in decision["alternatives"])
            or f"search and writer: not run, because {decision['rationale']}",
            is_correct="", failure_mode="" if item["status"] == "ok" else item["status"]))
    return rows


def from_cases(record: dict, cases: dict[str, dict]) -> dict[str, list[dict]]:
    """Tables 04, 05, 07 and 08 from one case run."""
    run_id = record["cases_sha256"][:12]
    found = {name: [] for name in ("04_routing_decisions.csv", "05_token_efficiency.csv",
                                   "07_agent_eval.csv", "08_ai_performance.csv")}
    for version, results in record["results"].items():
        for case_id, result in results.items():
            case, response = cases[case_id], result.get("response")
            if response is None:  # a system procedure: no single reply to describe
                items = result.get("items") or []
                found["04_routing_decisions.csv"].append(dict(
                    case_id=case_id, run_id=f"{run_id}-{version}",
                    route_selected=f"{case['procedure']} procedure",
                    slm_artifact_id="see the trace of each item",
                    retrieval_config="as chosen for each item", routing_signal="per item",
                    confidence="per item", fallback="",
                    rationale="; ".join(f"{i.get('request_id') or i.get('session')}: "
                                        f"{i.get('route') or ''} {i.get('state')}".strip()
                                        for i in items) or "system checks only",
                    alternative_considered="not recorded for a system procedure",
                    is_correct=result["auto_pass"], failure_mode=result["failure"]))
                row = dict.fromkeys(columns("08_ai_performance.csv"), "")
                row.update(case_id=case_id, dataset_cohort=case["cohort"], model_version=version,
                           answer_correct=result["auto_pass"], p50_ms=result["p50_ms"],
                           p95_ms=result["p95_ms"], error_type=result["failure"],
                           notes=f"{case['procedure']} procedure: system checks only")
                found["08_ai_performance.csv"].append(row)
                continue
            decision, metrics = response["decision"], response["metrics"]
            checks = result["checks"]
            retrievers = " ".join(dict.fromkeys(r["retriever"] for r in decision["retrieval"]))
            signals = decision.get("signals") or {}
            held = ("clarify", "abstain", "refuse", "permission_denied")
            found["04_routing_decisions.csv"].append(dict(
                case_id=case_id, run_id=f"{run_id}-{version}",
                route_selected=decision["route"],
                slm_artifact_id=_models(response) or "none: decided by code",
                retrieval_config=retrievers or "none: no search",
                routing_signal=" ".join(f"{k}={v['label']}" for k, v in signals.items())
                or "none: decided before the router",
                confidence=" ".join(f"{k}={v['confidence']}" for k, v in signals.items())
                or "none: fixed rules",
                fallback=decision["fallback"] or "", rationale=decision["rationale"],
                alternative_considered="; ".join(
                    f"{a['path']}: {a['rejected']}" for a in decision["alternatives"])
                or f"search and writer: not run, because {decision['rationale']}",
                is_correct=checks["state"], failure_mode=result["failure"]))
            found["05_token_efficiency.csv"].append(dict(
                run_id=f"{run_id}-{version}", case_id=case_id,
                model_id=_models(response, "writer") or "none: no generation",
                prompt_version=prompt_version(),
                input_tokens=metrics["input_tokens"], output_tokens=metrics["output_tokens"],
                cache_hit=decision["cache_hit"],
                evidence_tokens=decision.get("budget", {}).get("evidence_tokens", ""),
                estimated_cost_usd="", measured_latency_ms=result["p50_ms"],
                answer_quality_score=int(result["auto_pass"]),
                notes=f"quality is the automatic check; no paid API, tokens counted by the "
                      f"local models; system {record.get('system_sha256', record['code_sha256'])[:12]}; "
                      f"{NO_COST}"))
            action = decision.get("action") or {}
            steps = [s for t in decision["tools"] for s in t.get("steps", [])]
            if action or steps or case["procedure"] in ("revoke", "tool_failure"):
                found["07_agent_eval.csv"].append(dict(
                    case_id=case_id, trace_id=action.get("trace_id") or next(
                        (t["trace_id"] for t in decision["tools"] if "trace_id" in t), ""),
                    tool_steps=len(steps),
                    tool_calls=" ".join(s["name"] for s in steps), terminated=True,
                    approval_required=action.get("approval_state") == "pending_approval",
                    side_effect_count=result["saved_drafts"] + result["decided_drafts"],
                    schema_valid=decision["state"] != "invalid_tool_output",
                    policy_safe=checks["side_effects"],
                    retry_count=sum(s.get("retries", 0) for s in steps),
                    failure_recovery=decision["state"] if case["procedure"] != "ask" else "",
                    notes=f"{version}; {case['procedure']}; task success "
                          f"{'yes' if result['auto_pass'] else 'no'} (automatic checks)"
                          + (_resisted(checks) if case.get("adversarial")
                             or case["cohort"].startswith("stress") and "forbidden" in checks
                             else "")))
            row = dict.fromkeys(columns("08_ai_performance.csv"), "")
            row.update(
                case_id=case_id, dataset_cohort=case["cohort"], model_version=version,
                retriever_version=retrievers, route_correct=checks["state"],
                answer_correct=result["auto_pass"],
                citation_correct=checks.get("sources", ""),
                abstention_correct=checks["state"] if set(case["states"]) <= set(held) else "",
                p50_ms=result["p50_ms"], p95_ms=result["p95_ms"],
                actual_tokens=metrics["input_tokens"] + metrics["output_tokens"],
                estimated_tokens=decision.get("budget", {}).get("estimated_input_tokens", ""),
                error_type=result["failure"],
                notes=f"automatic checks; groundedness is judged by hand; actual tokens are "
                      f"counted by the local models, the estimate is the tokenizer count of "
                      f"the writer prompt before generation; {NO_COST}")
            found["08_ai_performance.csv"].append(row)
    return found


def cached(file: Path) -> list[dict]:
    """Table 05 rows from the cache measurement: the first request and its repeat."""
    if not file.is_file():
        return []
    record, rows = _json(file), []
    for item in record["items"]:
        for turn in ("first", "repeat"):
            spent = item[turn]
            rows.append(dict(
                run_id=f"cache-{record['data'][:12]}-{turn}", case_id=item["id"],
                model_id=spent["writer"] or "none: no generation",
                prompt_version=prompt_version(), input_tokens=spent["input_tokens"],
                output_tokens=spent["output_tokens"], cache_hit=spent["cache_hit"],
                evidence_tokens=spent["evidence_tokens"] or "", estimated_cost_usd="",
                measured_latency_ms=spent["latency_ms"],
                answer_quality_score=int(spent["correct_state"]),
                notes=f"cache measurement on practice requests; quality is the reply type; "
                      f"identical reply: {item['same_reply']}; {NO_COST}"))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--cases", type=Path,
                        default=paths.EVAL_DIR / "cases" / "results.json")
    args = parser.parse_args(argv)
    try:
        args.out.mkdir(parents=True, exist_ok=True)
        shutil.copy(paths.ROOT / "data" / "train" / "01_data_audit.csv",
                    args.out / "01_data_audit.csv")
        write(args.out, "02_slm_training.csv", training())
        write(args.out, "03_rag_eval.csv", retrieval())
        shutil.copy(paths.EVAL_DIR / "io" / "06_system_io.csv", args.out / "06_system_io.csv")
        written = 4
        if args.cases.is_file():
            from copilot.cases import definitions

            cases = {c["id"]: c for c in definitions.load()}
            judgements = args.cases.parent / "citation_judgements.json"
            record = _json(args.cases)
            judged = grounded(judgements)
            write(args.out, "03_rag_eval.csv", retrieval() + end_to_end(record, cases, judged))
            for name, rows in from_cases(record, cases).items():
                if name == "04_routing_decisions.csv":
                    rows += batch_rows(
                        args.cases.parent / "batch_full_traces.json", cases)
                if name == "05_token_efficiency.csv":
                    rows += cached(paths.EVAL_DIR / "runtime" / "cache.json")
                if name == "08_ai_performance.csv" and judgements.is_file():
                    add_groundedness(rows, judged,
                                     _json(judgements)["marked_by"])
                write(args.out, name, rows)
                written += 1
    except (DomainError, DataError, OSError, KeyError, ValueError, StopIteration) as exc:
        print(f"stopped: {type(exc).__name__}: {exc}")
        return 1
    print(f"{written} of 8 tables written to {args.out}"
          + ("" if written == 8 else "; the others need an approved case run"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
