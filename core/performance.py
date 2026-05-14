from collections import defaultdict
from typing import Any
from core.portfolio import ClosedTrade


class PerformanceTracker:
    def __init__(self):
        self._trades: list[ClosedTrade] = []

    def record(self, trade: ClosedTrade):
        self._trades.append(trade)

    def summary(self) -> dict[str, Any]:
        if not self._trades:
            return {}
        return _build_summary(self._trades)

    def by_strategy(self) -> dict[str, dict]:
        grouped: dict[str, list[ClosedTrade]] = defaultdict(list)
        for t in self._trades:
            grouped[t.strategy_name].append(t)
        return {name: _build_summary(trades) for name, trades in grouped.items()}

    def recent_trades(self, n: int = 50) -> list[dict]:
        return [t.to_dict() for t in reversed(self._trades[-n:])]


def _build_summary(trades: list[ClosedTrade]) -> dict:
    pnls = [t.pnl for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    total = sum(pnls)

    avg_win = sum(wins) / len(wins) if wins else 0
    avg_loss = abs(sum(losses) / len(losses)) if losses else 0
    expectancy = (len(wins) / len(pnls)) * avg_win - (len(losses) / len(pnls)) * avg_loss if pnls else 0

    # Max drawdown from running cumulative P&L
    running = 0
    peak = 0
    max_dd = 0
    for p in pnls:
        running += p
        peak = max(peak, running)
        max_dd = min(max_dd, running - peak)

    return {
        "total_trades": len(trades),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(len(wins) / len(pnls) * 100, 1) if pnls else 0,
        "total_pnl": round(total, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "expectancy": round(expectancy, 2),
        "max_drawdown": round(max_dd, 2),
        "pnl_series": [round(p, 2) for p in pnls],
    }
