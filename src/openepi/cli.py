"""Command line: ``openepi serve`` and ``openepi run``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="openepi", description="Computational epidemiology platform")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="start the API and web interface")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--database", help="database URL (default: OPENEPI_DATABASE_URL or openepi.db)")
    r = sub.add_parser("run", help="run an experiment file: {\"kind\": ..., \"spec\": {...}}")
    r.add_argument("file", type=Path)
    r.add_argument("-o", "--output", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn

        from .api import create_app
        uvicorn.run(create_app(a.database), host=a.host, port=a.port)
        return 0
    from .experiments import run
    from .experiments.run import environment, fingerprint
    try:
        q = json.loads(a.file.read_text(encoding="utf-8"))
        spec, result = run(q["kind"], q.get("spec", {}))
    except (OSError, KeyError, ValueError, RuntimeError) as e:
        print(f"openepi: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    text = json.dumps({"kind": q["kind"], "spec": spec, "result": result,
                       "fingerprint": fingerprint(result), "environment": environment()}, indent=1)
    if a.output:
        a.output.write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
