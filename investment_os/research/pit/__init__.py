"""Point-in-time (PIT) research data layer — G1 of the V0.3 programme.

Why a separate package: the price-only research layer in ``investment_os/research``
answers "what did the price do"; this one answers "what could an investor *know* on a
given date". The two questions have different failure modes, so they get different
tables and different tests.

Nothing here touches ``investment_os.db``. The store lives next to the existing
research database and is rebuildable from public sources.
"""

from investment_os.research.pit.store import PitStore, next_trading_day

__all__ = ["PitStore", "next_trading_day"]
