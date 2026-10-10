"""CLI entry point for the desktop bridge sidecar.

Used three ways:

  * by the Tauri Rust layer, which spawns it and reads the one-line handshake from
    stdout to learn the port and session token;
  * by a developer, to run the bridge manually against the isolated test database;
  * with ``--health``, as a packaging smoke test (does the frozen binary start, open
    SQLite and compute a portfolio with no project virtualenv present?).
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from pathlib import Path

DEFAULT_DB = Path(
    os.environ.get(
        "INVESTMENT_OS_DB",
        Path.home() / "Library" / "Application Support" / "com.investmentos.desktop" / "data" / "investment_os.db",
    )
)

HANDSHAKE_PREFIX = "INVESTMENT_OS_BRIDGE "


def _free_port(host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _run_health(db_path: Path, stale_days: int) -> int:
    """Self-check with no server: open the DB, verify integrity, compute a portfolio."""
    from investment_os.storage.repository import Repository
    from investment_os.api.desktop import build_app_data

    result: dict[str, object] = {"db_path": str(db_path), "db_exists": db_path.exists()}
    if not db_path.exists():
        print(json.dumps({**result, "ok": False, "error": "database missing"}, ensure_ascii=False))
        return 1
    try:
        repo = Repository(db_path)
        data = build_app_data(repo, scenario="healthy", stale_after_days=stale_days)
        result.update(
            {
                "ok": True,
                "accounts": len(data["accounts"]),
                "holdings": len(data["holdings"]),
                "watchlist": len(data["watchlist"]),
                "positions_valued": sum(1 for h in data["holdings"] if h["market_value"] is not None),
            }
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:  # pragma: no cover - defensive
        print(json.dumps({**result, "ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="investment_os.api", description="Investment OS read-only desktop bridge")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="path to the SQLite ledger")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (loopback only)")
    parser.add_argument("--port", type=int, default=0, help="0 = pick a free ephemeral port")
    parser.add_argument("--token", default=None, help="session token; generated when omitted")
    parser.add_argument("--stale-days", type=int, default=4, help="quote staleness threshold in days")
    parser.add_argument("--health", action="store_true", help="run a self-check and exit")
    args = parser.parse_args(argv)

    db_path = Path(args.db).expanduser()

    if args.health:
        return _run_health(db_path, args.stale_days)

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(f"拒绝绑定非回环地址：{args.host}", file=sys.stderr)
        return 2

    import secrets

    import uvicorn

    from investment_os.api.desktop import create_app

    token = args.token or secrets.token_urlsafe(32)
    port = args.port or _free_port(args.host)
    app = create_app(db_path, token, stale_after_days=args.stale_days)

    # The handshake must be the only thing on stdout; uvicorn logs go to stderr.
    print(HANDSHAKE_PREFIX + json.dumps({"port": port, "token": token, "pid": os.getpid(), "db": str(db_path)}), flush=True)
    uvicorn.run(app, host=args.host, port=port, log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
