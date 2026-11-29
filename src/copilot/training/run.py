"""Train one model.

    uv run python -m copilot.training.run --role router --smoke      # minutes, proves it works
    uv run python -m copilot.training.run --role router --run-id v1  # a real run
    uv run python -m copilot.training.run --role router --compare    # short comparison budget
    uv run python -m copilot.training.run --role router --run-id v1 --resume

--model picks a registry entry other than the active one for that role.
"""

import argparse
import json
import re
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from copilot import model_files
from copilot.config import load_settings
from copilot.domain.errors import DomainError
from copilot.registry import ROLES, load_registry
from copilot.training import data, trainer
from copilot.training.settings import for_comparison, load_role, load_smoke

RUN_ID = re.compile(r"[A-Za-z0-9_.-]{1,60}")


def like(settings, record: Path):
    """The same rounds as an earlier run: its epochs, saved epochs and early stop."""
    earlier = json.loads(record.read_text(encoding="utf-8"))["fixed"]["settings"]
    return replace(settings, epochs=earlier["epochs"],
                   save_epochs=tuple(earlier["save_epochs"]), patience=earlier["patience"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--role", required=True, choices=ROLES)
    parser.add_argument("--model", help="registry entry; default is the active one")
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--smoke", action="store_true")
    kind.add_argument("--compare", action="store_true",
                      help="the short budget used to compare candidate base models")
    parser.add_argument("--run-id")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--out", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--train-dir", type=Path,
                        help="another approved training set, for example the V1 copy")
    parser.add_argument("--like", type=Path,
                        help="an earlier run.json whose number of rounds to repeat")
    args = parser.parse_args(argv)

    registry = load_registry()
    if args.model:
        spec = registry.models.get(args.model)
        if spec is None or spec.role != args.role:
            parser.error(f"{args.model} is not a registered {args.role} model")
    else:
        spec = registry.active(args.role)
    if args.resume and not args.run_id:
        parser.error("--resume needs --run-id")
    run_id = args.run_id or (("smoke-" if args.smoke else "run-")
                             + datetime.now().strftime("%Y%m%d-%H%M%S"))
    if not RUN_ID.fullmatch(run_id) or run_id.startswith("."):
        parser.error("run ID may use letters, digits, dot, dash and underscore")

    try:
        settings = load_role(args.role)
        if args.compare:
            settings = for_comparison(args.role, settings)
        if args.like:
            settings = like(settings, args.like)
        plan = trainer.Plan(
            spec, model_files.verify(spec), settings, load_settings(),
            data.load_splits(args.role, **({"train_dir": args.train_dir} if args.train_dir
                                           else {})), args.out / spec.key / run_id,
            load_smoke(args.role) if args.smoke else None)
        record = trainer.train(plan, resume=args.resume)
    except (DomainError, ValueError) as exc:
        print(f"stopped: {exc}")
        return 1
    params = record["parameters"]
    print(f"{spec.key}: {record['status']}, {record['epochs_completed']} epoch(s), "
          f"{record['train_minutes']} training minutes, peak {record['peak_ram_gib']} GiB")
    print(f"weights changed: {params['changed']:,} of {params['trainable']:,} trainable")
    if "projection" in record:
        p = record["projection"]
        print(f"full run estimate: about {p['estimated_minutes']} minutes "
              f"for {p['epochs']} epochs")
    print(f"log: {plan.run_dir / 'run.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
