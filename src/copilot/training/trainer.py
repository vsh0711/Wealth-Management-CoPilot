"""The training loop: seeded, memory-limited, checkpointed, resumable and logged."""

import csv
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from copilot import model_files, paths, smoke
from copilot.config import ConfigError, Settings
from copilot.domain.errors import DataError
from copilot.registry import ModelSpec
from copilot.training import data
from copilot.training.monitor import MemoryMonitor
from copilot.training.settings import RoleSettings, Smoke

RUNS_DIR = paths.ARTIFACTS_DIR / "runs"
STATE = "resume_state.pt"
CLIP_NORM = 1.0
# Files whose content can change what a training run does.
FINGERPRINTED = tuple(f"src/copilot/{name}" for name in (
    "training/", "datasets/", "router/", "judge/", "writer/", "config.py", "model_files.py", "registry.py", "runtime.py"
)) + ("uv.lock",)


@dataclass
class Plan:
    spec: ModelSpec
    model_folder: Path
    settings: RoleSettings
    project: Settings
    splits: data.Splits
    run_dir: Path
    smoke: Smoke | None = None


def learning_rate_factor(step: int, total: int, warmup: int) -> float:
    """Linear rise over `warmup` updates, then linear fall towards zero."""
    if step < warmup:
        return (step + 1) / (warmup + 1)
    return max(0.0, (total - step) / max(1, total - warmup))


def write_json(path: Path, value) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def write_history(path: Path, history: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(history[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(history)


def trainable(model) -> dict:
    return {name: p for name, p in model.named_parameters() if p.requires_grad}


def frozen_fingerprint(model) -> str:
    """A hash of every weight that must not change."""
    digest = hashlib.sha256()
    for name, p in sorted(model.named_parameters()):
        if not p.requires_grad:
            digest.update(name.encode())
            digest.update(p.detach().contiguous().numpy().tobytes())
    return digest.hexdigest()


def environment() -> dict:
    import peft
    import psutil
    import torch
    import transformers

    commit = None
    try:
        found = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=paths.ROOT,
                               capture_output=True, text=True, timeout=5)
        commit = found.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    return {"cpu": smoke.cpu_name(), "logical_cores": psutil.cpu_count(),
            "ram_gib": round(psutil.virtual_memory().total / 1024**3, 1),
            "platform": platform.platform(), "python": platform.python_version(),
            "torch": torch.__version__, "transformers": transformers.__version__,
            "peft": peft.__version__, "threads": torch.get_num_threads(),
            "code_commit": commit}


def code_fingerprint(root: Path = paths.ROOT) -> dict:
    """Hashes of the code and dependency lock, so a run can be traced without Git.

    Line endings are ignored, so the same code gives the same result on every system.
    """
    found = sorted((root / "src").rglob("*.py")) + [root / "uv.lock"]
    files = {f.relative_to(root).as_posix():
             hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
             for f in found if f.is_file()}
    # Only the training code and what it imports decide the overall value.
    combined = hashlib.sha256()
    for name, digest in files.items():
        if name.startswith(FINGERPRINTED):
            combined.update(f"{name} {digest}\n".encode())
    return {"sha256": combined.hexdigest(), "files": files}


def checkpoint(task, folder: Path) -> dict:
    """Save the artifact and return its files with sizes and hashes."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    task.save(folder)
    files = {f.name: {"bytes": f.stat().st_size, "sha256": model_files.sha256(f)}
             for f in sorted(folder.iterdir()) if f.is_file()}
    return {"files": files, "bytes": sum(f["bytes"] for f in files.values())}


def fixed_facts(plan: Plan, settings: RoleSettings) -> dict:
    """Everything that must be identical for a run to be resumed."""
    return {"model": asdict(plan.spec), "data": plan.splits.hashes,
            "seed": plan.project.seed,
            "settings": json.loads(json.dumps(asdict(settings))),
            "smoke": asdict(plan.smoke) if plan.smoke else None}


def train(plan: Plan, resume: bool = False, stop_after: int | None = None,
          log=print) -> dict:
    """Run training and return the run record (also written to run.json).

    `stop_after` ends the process early after that epoch, leaving resumable state.
    """
    from copilot.runtime import cap_threads, set_seed
    from copilot.training.plots import loss_curves

    cap_threads(plan.project.threads)
    import torch

    from copilot.training.tasks import build_task, label_counts

    settings, seed = plan.settings, plan.project.seed
    train_rows, validation_rows = plan.splits.train, plan.splits.validation
    save_epochs, epochs = settings.save_epochs, settings.epochs
    if plan.smoke:
        train_rows = data.spread(train_rows, plan.smoke.train_rows)
        validation_rows = data.spread(validation_rows, plan.smoke.validation_rows)
        epochs, save_epochs = plan.smoke.epochs, (plan.smoke.epochs,)

    facts = fixed_facts(plan, settings)
    run_file, state_file = plan.run_dir / "run.json", plan.run_dir / STATE
    previous = None
    if resume:
        if not state_file.is_file():
            raise DataError(f"nothing to resume in {plan.run_dir}")
        previous = json.loads(run_file.read_text(encoding="utf-8"))
        if previous["fixed"] != facts:
            raise ConfigError("model, data, seed or settings changed since this run started")
    elif plan.run_dir.exists():
        raise ConfigError(f"{plan.run_dir} already exists; resume it or use a new run ID")
    plan.run_dir.mkdir(parents=True, exist_ok=True)

    record = previous or {
        "run_id": plan.run_dir.name, "role": plan.spec.role, "smoke": bool(plan.smoke),
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": "python -m copilot.training.run " + " ".join(sys.argv[1:]),
        "fixed": facts, "history": [], "checkpoints": {}, "sessions": 0}
    record.update(status="running", error=None)
    record["sessions"] += 1
    code = code_fingerprint()
    record.setdefault("code", code)
    if code["sha256"] != record["code"]["sha256"]:
        record.setdefault("resumed_with_other_code", []).append(
            {"session": record["sessions"], "sha256": code["sha256"]})
        log("note: the code changed since this run started; this is recorded in run.json")
    write_json(run_file, record)

    try:
        with MemoryMonitor(plan.project.ram_cap_gb) as memory:
            set_seed(seed)  # also fixes the new layers' starting weights
            began = time.perf_counter()
            task = build_task(plan.spec, plan.model_folder, settings)
            record["load_seconds"] = round(time.perf_counter() - began, 2)
            memory.check()
            examples = task.encode(train_rows)
            truncated_train, task.truncated = task.truncated, 0
            validation = task.encode(validation_rows)
            record["rows"] = {"train": len(examples), "validation": len(validation),
                              "train_truncated": truncated_train,
                              "validation_truncated": task.truncated,
                              "train_labels": label_counts(plan.spec.role, train_rows)}

            parameters = trainable(task.model)
            initial = {n: p.detach().clone() for n, p in parameters.items()}
            frozen_before = frozen_fingerprint(task.model)
            batches = math.ceil(len(examples) / settings.batch_size)
            per_epoch = math.ceil(batches / settings.accumulate)
            total = per_epoch * epochs
            optimiser = torch.optim.AdamW(task.parameter_groups(),
                                          weight_decay=settings.weight_decay)
            warmup = int(total * settings.warmup_share)
            schedule = torch.optim.lr_scheduler.LambdaLR(
                optimiser, lambda step: learning_rate_factor(step, total, warmup))

            start = 1
            if resume:
                state = torch.load(state_file, weights_only=True)
                with torch.no_grad():
                    for name, value in state["weights"].items():
                        parameters[name].copy_(value)
                optimiser.load_state_dict(state["optimiser"])
                schedule.load_state_dict(state["schedule"])
                start = state["epoch"] + 1

            record["environment"] = environment()
            for epoch in range(start, epochs + 1):
                # Seeding per epoch makes a resumed run match an uninterrupted one.
                torch.manual_seed(seed * 1000 + epoch)
                order = torch.randperm(len(examples)).tolist()
                task.model.train()
                began, summed, seen = time.perf_counter(), 0.0, 0
                for number in range(batches):
                    chosen = order[number * settings.batch_size:(number + 1) * settings.batch_size]
                    loss, count = task.loss([examples[i] for i in chosen])
                    if not torch.isfinite(loss):
                        raise DataError(f"loss became {loss.item()} in epoch {epoch}")
                    group_start = number - number % settings.accumulate
                    group = min(settings.accumulate, batches - group_start)
                    (loss / group).backward()
                    summed, seen = summed + loss.item() * count, seen + count
                    if (number + 1) % settings.accumulate == 0 or number + 1 == batches:
                        torch.nn.utils.clip_grad_norm_(parameters.values(), CLIP_NORM)
                        optimiser.step()
                        schedule.step()
                        optimiser.zero_grad(set_to_none=True)
                    memory.check()
                train_seconds = time.perf_counter() - began
                began = time.perf_counter()
                metrics = task.evaluate(validation)
                validation_seconds = time.perf_counter() - began
                memory.check()
                entry = {"epoch": epoch, "updates": per_epoch * epoch,
                         "train_loss": round(summed / seen, 6),
                         **{k: round(v, 6) for k, v in metrics.items()},
                         "train_seconds": round(train_seconds, 2),
                         "validation_seconds": round(validation_seconds, 2),
                         "peak_ram_gib": round(memory.peak_gib, 3)}
                record["history"].append(entry)
                write_history(plan.run_dir / "history.csv", record["history"])
                log(f"epoch {epoch}/{epochs}: train {entry['train_loss']:.4f} "
                    f"val {entry['val_loss']:.4f} in {train_seconds:.0f}s, "
                    f"peak {memory.peak_gib:.2f} GiB")

                best = min(record["history"], key=lambda h: h["val_loss"])
                record["best_epoch"] = best["epoch"]
                if epoch in save_epochs:
                    record["checkpoints"][f"epoch-{epoch}"] = checkpoint(
                        task, plan.run_dir / f"epoch-{epoch}")
                if best["epoch"] == epoch:
                    if epoch in save_epochs:
                        shutil.rmtree(plan.run_dir / "best", ignore_errors=True)
                        record["checkpoints"].pop("best", None)
                    else:
                        record["checkpoints"]["best"] = checkpoint(task, plan.run_dir / "best")
                torch.save({"epoch": epoch,
                            "weights": {n: p.detach() for n, p in parameters.items()},
                            "optimiser": optimiser.state_dict(),
                            "schedule": schedule.state_dict()},
                           state_file.with_suffix(".tmp"))
                state_file.with_suffix(".tmp").replace(state_file)
                write_json(run_file, record)

                if stop_after == epoch and epoch < epochs:
                    record["status"] = "paused"
                    write_json(run_file, record)
                    return record
                if settings.patience and epoch - best["epoch"] >= settings.patience:
                    record["stopped_early"] = (
                        f"no improvement for {settings.patience} epochs after {best['epoch']}")
                    break

            with torch.no_grad():
                changed = {n: int((p != initial[n]).sum()) for n, p in parameters.items()}
            if frozen_fingerprint(task.model) != frozen_before:
                raise DataError("frozen weights changed during training")
            record["parameters"] = {
                "total": sum(p.numel() for p in task.model.parameters()),
                "trainable": sum(p.numel() for p in parameters.values()),
                "changed": sum(changed.values()),
                "tensors_unchanged": sorted(n for n, c in changed.items() if not c),
                "frozen_unchanged": True}
    except BaseException as exc:
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        write_json(run_file, record)
        raise

    history = record["history"]
    record.update(
        status="complete", epochs_completed=history[-1]["epoch"],
        train_minutes=round(sum(h["train_seconds"] for h in history) / 60, 3),
        validation_minutes=round(sum(h["validation_seconds"] for h in history) / 60, 3),
        peak_ram_gib=max(h["peak_ram_gib"] for h in history))
    if plan.smoke:
        record["projection"] = project(record, len(plan.splits.train),
                                       len(plan.splits.validation), settings.epochs)
        # Smoke checkpoints prove saving works; their hashes stay in the log.
        for name in record["checkpoints"]:
            shutil.rmtree(plan.run_dir / name, ignore_errors=True)
        record["checkpoint_files_removed"] = True
    state_file.unlink(missing_ok=True)
    loss_curves(history, plan.run_dir / "loss.png", plan.run_dir.name)
    write_json(run_file, record)
    return record


def project(record: dict, train_rows: int, validation_rows: int, epochs: int) -> dict:
    """Scale measured smoke timing to a full run. A rough guide, not a measurement."""
    seen = record["rows"]
    last = record["history"][-1]
    train_epoch = last["train_seconds"] / seen["train"] * train_rows
    validation_epoch = last["validation_seconds"] / seen["validation"] * validation_rows
    return {"epochs": epochs, "train_rows": train_rows,
            "estimated_minutes": round((train_epoch + validation_epoch) * epochs / 60, 1),
            "basis": f"{seen['train']} rows spread across lengths, one epoch"}
