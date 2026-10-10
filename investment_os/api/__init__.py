"""Read-only desktop bridge for Investment OS.

This package exposes the *existing* accounting/research modules over a minimal,
loopback-only HTTP surface so the React desktop UI can read real data instead of
design fixtures. It deliberately contains **no** accounting logic of its own: every
number comes from ``investment_os.storage`` / ``investment_os.portfolio``.

Design constraints (see design-brief-desktop/03 + 07):
  * bind 127.0.0.1 only, never 0.0.0.0 or a LAN address;
  * a per-session token is required on every route;
  * only GET routes exist — the bridge cannot mutate the ledger;
  * no demo/offline quote may enter a valuation.
"""

from __future__ import annotations

from investment_os.api.desktop import create_app

__all__ = ["create_app"]
