"""Score V0, V1 and V2 of every role on the untouched test rows, once.

    uv run python -m copilot.heldout_scores

Nothing is fitted on test rows and a saved result is never replaced. Judge V0 thresholds come
from the V1 training rows, as in the V0 validation result.
"""

import argparse
import json
import sys
from pathlib import Path

from copilot import model_files, paths
from copilot.config import load_settings, read_toml
from copilot.datasets import build, heldout, train, writer_extra
from copilot.domain.errors import DataError, DomainError
from copilot.registry import load_registry
from copilot.training import data, trainer
from copilot.training.monitor import MemoryMonitor
from copilot import v2rules

CHOSEN_FILE = paths.CONFIG_DIR / "test_eval.toml"
OUT_DIR = paths.EVAL_DIR / "test"
ROLES = ("router", "judge", "writer")
VERSIONS = {"router": ("V0", "V1", "V2"), "judge": ("V0", "V1", "V2"),
            "writer": ("V0-plain", "V0-instructed", "V1", "V2")}


def test_rows(role: str, folder: Path = heldout.HELDOUT_DIR) -> tuple[list[dict], dict]:
    """The frozen test rows and the approved extra ones, checked against their manifests."""
    frozen = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if frozen["status"] != "frozen":
        raise DataError("the test set is not frozen")
    base = folder / f"{role}_test.jsonl"
    hashes = {base.name: build.digest(base)}
    if hashes[base.name] != frozen["files"][base.name]["sha256"]:
        raise DataError(f"data differs from its manifest: {base.name}")
    rows = data.read_rows(base)
    extra_dir = folder / ("extra" if role == "router" else f"extra_{role}")
    name = f"{role}_test_extra.jsonl"
    added, found = data.frozen_extra(extra_dir, name)
    if not added:
        raise DataError(f"the extra {role} test rows are not frozen")
    hashes |= found
    if role == "writer":
        facts, found = _facts(extra_dir)
        hashes |= found
        rows = [dict(r, facts=facts[r["id"]], language=heldout.language_of(r["question"]))
                for r in rows]
    return rows + added, hashes


def _facts(folder: Path) -> tuple[dict, dict]:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    file = folder / writer_extra.FACTS_OUTPUT
    found = build.digest(file)
    if found != manifest["files"][file.name]["sha256"]:
        raise DataError(f"data differs from its manifest: {file.name}")
    return json.loads(file.read_text(encoding="utf-8")), {file.name: found}


def checkpoint_folder(spec, chosen: str, runs_dir: Path) -> tuple[Path, dict]:
    """The saved weights, checked against their run log."""
    run_id, checkpoint = chosen.split("/")
    run_dir = runs_dir / spec.key / run_id
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    saved = record["checkpoints"].get(checkpoint)
    if record["status"] != "complete" or saved is None:
        raise DataError(f"{spec.key}/{chosen} is not a finished checkpoint")
    for name, facts in saved["files"].items():
        file = run_dir / checkpoint / name
        if not file.is_file() or model_files.sha256(file) != facts["sha256"]:
            raise DataError(f"{file} is missing or differs from the run log")
    return run_dir / checkpoint, {n: f["sha256"] for n, f in saved["files"].items()}


def score_one(role: str, version: str, spec, folder: Path, rows: list[dict]) -> dict:
    base = version.startswith("V0")
    if role == "router":
        from copilot.router import evaluate as router
        from copilot.router.models import Baseline, Checkpoint

        settings = router.load_router_settings()
        model = Baseline(spec, folder, router.descriptions(), router.load_role(role).max_length,
                         settings["baseline"]["similarity_scale"]) if base else Checkpoint(folder)
        return router.score(model, rows, settings)
    if role == "judge":
        from copilot.judge import evaluate as judge
        from copilot.judge.models import Checkpoint, Relevance

        settings = judge.load_judge_settings()
        if not base:
            return judge.score_checkpoint(Checkpoint(folder), rows, settings)
        fitted_on = data.read_rows(train.TRAIN_DIR / "v1" / "judge_train.jsonl")
        return judge.score_baseline(Relevance(folder, judge.load_role(role).max_length),
                                    fitted_on, rows, data.head_labels(role)["label"], settings)
    from copilot.writer import data as writer_data
    from copilot.writer import evaluate as writer
    from copilot.writer.generate import Writer

    settings = writer.load_writer_settings()
    instructions = settings["baseline"]["instructions"] if version == "V0-instructed" else ""
    source = train.TRAIN_DIR / "v1" if version == "V1" else train.TRAIN_DIR
    model = Writer(model_files.verify(spec), None if base else folder, instructions)
    return writer.score(model, rows, settings, writer_data.training_answers(source))


def result_file(role: str, version: str, out_dir: Path) -> Path:
    return out_dir / f"{role}__{version}.json"


def run(role: str, out_dir: Path = OUT_DIR, runs_dir: Path = trainer.RUNS_DIR,
        scorer=score_one, log=print) -> dict:
    spec = load_registry().active(role)
    # A model that replaced another has its own folder, so the earlier results stay.
    if (out_dir / spec.key).is_dir():
        out_dir = out_dir / spec.key
    chosen, rules = read_toml(CHOSEN_FILE), v2rules.load_rules()
    rows, hashes = test_rows(role)
    out_dir.mkdir(parents=True, exist_ok=True)
    found = {}
    for version in VERSIONS[role]:
        target = result_file(role, version, out_dir)
        if target.is_file():
            saved = json.loads(target.read_text(encoding="utf-8"))
            if saved.get("model", spec.key) != spec.key:
                raise DataError(f"{target.name} belongs to {saved['model']}; it is not replaced")
            if saved["data"] != hashes:
                raise DataError(f"{target.name} was scored on other data; it is not replaced")
            found[version] = saved
            log(f"{target.name}: already scored")
            continue
        if version.startswith("V0"):
            folder, files, name = model_files.verify(spec), None, None
        else:
            name = chosen[version.lower()][role]
            folder, files = checkpoint_folder(spec, name, runs_dir)
        with MemoryMonitor(load_settings().ram_cap_gb) as memory:
            result = scorer(role, version, spec, folder, rows)
            memory.check()
        # A temperature would be fitted on the test labels, so none is kept.
        result.pop("calibration", None)
        result = {"model": spec.key, "base_model": spec.hf_id, "revision": spec.revision,
                  "version": version, "checkpoint": name, "files": files, "split": "test",
                  "data": hashes, "peak_ram_gib": round(memory.peak_gib, 3), **result}
        result["rules_score"] = v2rules.SCORERS[role](result, rules)
        result["environment"] = trainer.environment()
        result["code_sha256"] = trainer.code_fingerprint()["sha256"]
        trainer.write_json(target, result)
        found[version] = result
        log(f"{target.name}: {result['rules_score']}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--role", nargs="+", choices=ROLES, default=list(ROLES))
    args = parser.parse_args(argv)
    from copilot.runtime import cap_threads

    cap_threads(load_settings().threads)
    try:
        for role in args.role:
            run(role)
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"done. Results are in {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
