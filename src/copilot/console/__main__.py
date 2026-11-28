"""Start the local console.

    uv run python -m copilot.console           # then open the address it prints

Needs the models and the search index. It listens on this computer only.
"""

import argparse
import sys

from copilot.console.app import Console, load_console_settings
from copilot.console.server import HOST, Server, static_files
from copilot.domain.errors import DomainError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, help="default: config/console.toml")
    args = parser.parse_args(argv)
    try:
        settings = load_console_settings()
        files = static_files()
        if "/" not in files:
            print("stopped: the page is not built (see README, Console)")
            return 1

        def make():
            from copilot.engine.build import Parts

            return Console(Parts().engine(), settings)

        print("loading models, about 10 seconds ...", flush=True)
        server = Server(make, args.port or settings["port"], settings["max_body_bytes"], files)
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"console ready: http://{HOST}:{server.server_address[1]}  (Ctrl+C stops it)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
