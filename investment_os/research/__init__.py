"""Research domain: research cards (existing) + reproducible quant lab (new).

The quant engine is isolated from the ledger by design: it reads public market data and
writes only to ``$APP_DATA_DIR/research/``. It never opens ``investment_os.db`` and never
touches portfolio accounting — research prices are *research* data, not the official
daily close used for valuation (AGENTS.md §3 / §7.3).
"""

from __future__ import annotations

__all__ = ["paths"]
