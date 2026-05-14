import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger("autotrade.portfolio")


@dataclass
class Position:
    symbol: str
    strategy_name: str
    side: str               # BUY or SELL
    quantity: int
    entry_price: float
    take_profit: float
    stop_loss: float
    entry_time: datetime = field(default_factory=datetime.now)
    current_price: float = 0.0
    ib_order_id: Optional[int] = None

    @property
    def unrealized_pnl(self) -> float:
        if self.current_price == 0:
            return 0.0
        if self.side == "BUY":
            return (self.current_price - self.entry_price) * self.quantity
        return (self.entry_price - self.current_price) * self.quantity

    @property
    def pnl_pct(self) -> float:
        if self.entry_price == 0:
            return 0.0
        return self.unrealized_pnl / (self.entry_price * self.quantity) * 100

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "strategy": self.strategy_name,
            "side": self.side,
            "quantity": self.quantity,
            "entry_price": self.entry_price,
            "current_price": self.current_price,
            "take_profit": self.take_profit,
            "stop_loss": self.stop_loss,
            "unrealized_pnl": round(self.unrealized_pnl, 2),
            "pnl_pct": round(self.pnl_pct, 2),
            "entry_time": self.entry_time.isoformat(),
        }


@dataclass
class ClosedTrade:
    symbol: str
    strategy_name: str
    side: str
    quantity: int
    entry_price: float
    exit_price: float
    exit_reason: str
    entry_time: datetime
    exit_time: datetime = field(default_factory=datetime.now)

    @property
    def pnl(self) -> float:
        if self.side == "BUY":
            return (self.exit_price - self.entry_price) * self.quantity
        return (self.entry_price - self.exit_price) * self.quantity

    @property
    def pnl_pct(self) -> float:
        return self.pnl / (self.entry_price * self.quantity) * 100

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "strategy": self.strategy_name,
            "side": self.side,
            "quantity": self.quantity,
            "entry_price": self.entry_price,
            "exit_price": self.exit_price,
            "exit_reason": self.exit_reason,
            "pnl": round(self.pnl, 2),
            "pnl_pct": round(self.pnl_pct, 2),
            "entry_time": self.entry_time.isoformat(),
            "exit_time": self.exit_time.isoformat(),
        }


class Portfolio:
    def __init__(self):
        self.open_positions: list[Position] = []
        self.closed_trades: list[ClosedTrade] = []

    def add_position(self, position: Position):
        self.open_positions.append(position)
        logger.info(f"Opened {position.side} position: {position.quantity} {position.symbol} @ {position.entry_price:.2f}")

    def close_position(self, position: Position, exit_price: float, reason: str) -> ClosedTrade:
        self.open_positions.remove(position)
        trade = ClosedTrade(
            symbol=position.symbol,
            strategy_name=position.strategy_name,
            side=position.side,
            quantity=position.quantity,
            entry_price=position.entry_price,
            exit_price=exit_price,
            exit_reason=reason,
            entry_time=position.entry_time,
        )
        self.closed_trades.append(trade)
        logger.info(f"Closed {trade.symbol}: P&L={trade.pnl:.2f} ({trade.pnl_pct:.1f}%) reason={reason}")
        return trade

    def update_prices(self, prices: dict[str, float]):
        for pos in self.open_positions:
            if pos.symbol in prices:
                pos.current_price = prices[pos.symbol]

    def open_for(self, symbol: str, strategy_name: str) -> list[Position]:
        return [p for p in self.open_positions if p.symbol == symbol and p.strategy_name == strategy_name]

    def total_unrealized_pnl(self) -> float:
        return sum(p.unrealized_pnl for p in self.open_positions)

    def total_realized_pnl(self) -> float:
        return sum(t.pnl for t in self.closed_trades)
