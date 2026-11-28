"""The approval desk, from the command line.

    uv run python -m copilot.agent list
    uv run python -m copilot.agent show TRACE_ID
    uv run python -m copilot.agent approve TRACE_ID --session S-RISK --set trigger_id=T-1
    uv run python -m copilot.agent deny TRACE_ID --session S-RISK
    uv run python -m copilot.agent commit TRACE_ID --session S-RISK

Nothing is sent or executed: a commit records the approved draft in a local database.
"""

import argparse
import json
import sys

from copilot.agent.build import build_agent
from copilot.agent.tools import ToolFailure


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("list", "show", "approve", "deny", "commit"))
    parser.add_argument("trace_id", nargs="?")
    parser.add_argument("--session")
    parser.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE")
    args = parser.parse_args(argv)
    agent = build_agent()
    if args.what == "list":
        for item in agent.store.all():
            print(f"{item['trace_id']}  {item['state']:17} {item['action']:16} {item['subject']}")
        return 0
    if not args.trace_id:
        parser.error("a trace ID is needed")
    if args.what == "show":
        print(json.dumps({"action": agent.store.get(args.trace_id),
                          "history": agent.store.history(args.trace_id)}, indent=2,
                         ensure_ascii=False))
        return 0
    if not args.session:
        parser.error("--session is needed")
    try:
        if args.what == "approve":
            fields = dict(item.split("=", 1) for item in args.set)
            done = agent.approve(args.trace_id, args.session, fields)
        else:
            done = getattr(agent, args.what)(args.trace_id, args.session)
    except (ToolFailure, ValueError) as exc:
        print(f"refused: {exc}")
        return 1
    print(f"{done['trace_id']}: {done['state']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
