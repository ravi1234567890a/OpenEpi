"""Command line: ``epiloom serve`` and ``epiloom run``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="epiloom", description="Computational epidemiology platform")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="start the API and web interface")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--database", help="database URL (default: EPILOOM_DATABASE_URL or epiloom.db)")
    r = sub.add_parser("run", help="run an experiment file: {\"kind\": ..., \"spec\": {...}}")
    r.add_argument("file", type=Path)
    r.add_argument("-o", "--output", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn

        from .api import create_app
        from .api.guard import Settings

        settings = Settings()
        if a.host not in ("127.0.0.1", "localhost", "::1") and settings.mode == "this machine only":
            print(f"epiloom: listening on {a.host}, but only this machine will be answered. Set "
                  "EPILOOM_TOKEN to share it with a trusted group (see docs/DEPLOYMENT.md).",
                  file=sys.stderr)
        print(f"epiloom: access is {settings.mode}.", file=sys.stderr)
        uvicorn.run(create_app(a.database, settings=settings), host=a.host, port=a.port)
        return 0
    from .experiments import run
    from .experiments.run import environment, fingerprint
    try:
        q = json.loads(a.file.read_text(encoding="utf-8"))
        if not isinstance(q, dict) or "kind" not in q:
            raise ValueError('The file must hold an object like {"kind": "simulate", "spec": {}}.')
        spec, result = run(q["kind"], q.get("spec", {}))
    except (OSError, ValueError, RuntimeError) as e:
        if isinstance(e, ValidationError):
            e = ValueError("; ".join(f"{'.'.join(map(str, x['loc'])) or 'settings'}: {x['msg']}"
                                     for x in e.errors()))
        print(f"epiloom: {e}", file=sys.stderr)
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
