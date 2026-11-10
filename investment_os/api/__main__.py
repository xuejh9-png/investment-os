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

# Canonical ledger location. Kept in sync with `investment_os/config.py:APP_DATA_DIR`
# (design-brief-desktop/07 §1: official SQLite lives under Application Support).
# This module deliberately does NOT import `config`, because the frozen sidecar must stay
# on stdlib + FastAPI/uvicorn only and `config` pulls in python-dotenv. If you change the
# location, change both places.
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


def _exit_when_parent_dies(parent_pid: int | None = None) -> None:
    """Exit if the process that spawned us disappears.

    A frozen (PyInstaller one-file) app is not reaped by the OS along with its parent, so
    a crashed desktop shell would otherwise leave a headless service running forever.

    We cannot rely on ``os.getppid()``: under one-file packaging the direct parent is the
    PyInstaller bootloader, not the shell, so the ppid never changes when the shell dies.
    The shell therefore passes its own pid via ``--parent-pid`` and we poll for it.
    """
    import threading
    import time

    watched = parent_pid if (parent_pid and parent_pid > 1) else os.getppid()

    def alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def watch() -> None:
        while True:
            time.sleep(2.0)
            if not alive(watched):
                os._exit(0)

    threading.Thread(target=watch, name="parent-watchdog", daemon=True).start()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="investment_os.api", description="Investment OS read-only desktop bridge")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="path to the SQLite ledger")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (loopback only)")
    parser.add_argument("--port", type=int, default=0, help="0 = pick a free ephemeral port")
    parser.add_argument("--token", default=None, help="session token; generated when omitted")
    parser.add_argument(
        "--token-stdin",
        action="store_true",
        help="read the session token from the first stdin line instead of argv (keeps it out of `ps`)",
    )
    parser.add_argument("--stale-days", type=int, default=4, help="quote staleness threshold in days")
    parser.add_argument("--health", action="store_true", help="run a self-check and exit")
    parser.add_argument("--parent-pid", type=int, default=0, help="pid of the desktop shell; exit when it dies")
    parser.add_argument(
        "--print-handshake",
        action="store_true",
        help="force printing the port/token handshake line (never do this when logging stdout)",
    )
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

    generated = args.token is None and not args.token_stdin
    token = args.token
    if args.token_stdin:
        # The desktop shell writes exactly one line, then keeps the pipe open. Reading a
        # single line is deliberate: it cannot be confused with the health-check path.
        line = sys.stdin.readline(4096)
        token = line.strip() or None
        if not token:
            print("没有从标准输入收到会话令牌，拒绝启动。", file=sys.stderr)
            return 3
    if token is None:
        token = secrets.token_urlsafe(32)
    port = args.port or _free_port(args.host)
    app = create_app(db_path, token, stale_after_days=args.stale_days)

    # SECURITY: never print the token when the caller supplied it. The desktop shell
    # logs our stdout to bridge.log, and a session token must not end up in a log file.
    # The line is only emitted when we generated the token ourselves (interactive/dev use)
    # or when explicitly requested.
    if generated or args.print_handshake:
        print(
            HANDSHAKE_PREFIX
            + json.dumps({"port": port, "token": token, "pid": os.getpid(), "db": str(db_path)}),
            flush=True,
        )

    _exit_when_parent_dies(args.parent_pid)

    # L-18 / Gate 3: one guarded daily-close write per trading day, only after 15:10
    # Shanghai time. In-process on purpose — no launchd agent, no always-on daemon.
    # `INVESTMENT_OS_DAILY_REFRESH=0` disables it (used by tests and by anyone who wants
    # a strictly read-only bridge).
    if os.environ.get("INVESTMENT_OS_DAILY_REFRESH", "1") != "0":
        from investment_os.data.daily_close import start_daily_refresh
        from investment_os.storage.repository import Repository

        start_daily_refresh(Repository(db_path))

    # Research snapshot: computed out-of-band, never inside a request. If today's snapshot
    # is missing or stale, rebuild it in a worker thread so the first paint is immediate
    # and /api/research/board can report "NOT_READY" honestly while it runs.
    # `INVESTMENT_OS_RESEARCH_AUTO=0` disables the background download entirely.
    if os.environ.get("INVESTMENT_OS_RESEARCH_AUTO", "1") != "0":
        try:
            from investment_os.research import snapshot as research_snapshot

            existing = research_snapshot.load_snapshot()
            if existing is None or existing.get("stale"):
                research_snapshot.build_in_background(include_experiments=False)
        except Exception as exc:  # research must never block the ledger bridge
            print(f"research snapshot skipped: {type(exc).__name__}: {exc}", file=sys.stderr)

    # Opportunity radar: weekdays at 19:00 Asia/Shanghai, in-process, plus a catch-up for
    # any slot missed while the Mac slept or the app was closed. `INVESTMENT_OS_RADAR_AUTO=0`
    # disables it. Deliberately not a launchd agent: registering a system-level task is a
    # separate capability that needs its own approval, so closing the window still stops it.
    if os.environ.get("INVESTMENT_OS_RADAR_AUTO", "1") != "0":
        try:
            from investment_os.research.radar_scheduler import start_radar_scheduler

            start_radar_scheduler()
        except Exception as exc:  # a scheduler problem must never block the ledger bridge
            print(f"radar scheduler skipped: {type(exc).__name__}: {exc}", file=sys.stderr)

    uvicorn.run(app, host=args.host, port=port, log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
