import logging
from datetime import datetime
from typing import Optional

from ib_insync import IB, MarketOrder

from core.portfolio import Portfolio, Position
from core.strategy_loader import Strategy

logger = logging.getLogger("autotrade.orders")


class OrderManager:
    def __init__(self, ib: IB, portfolio: Portfolio):
        self.ib = ib
        self.portfolio = portfolio
        self._contracts: dict = {}

    async def open_position(self, symbol: str, strategy: Strategy, price: float) -> Optional[Position]:
        """Place a market entry order and register the position."""
        risk = strategy.risk
        quantity = int(risk.max_position_value / price)
        if quantity < 1:
            logger.warning(f"Position size too small for {symbol} @ {price:.2f}")
            return None

        side = strategy.entry.side
        exit_cfg = strategy.exit

        if side == "BUY":
            take_profit = round(price * (1 + exit_cfg.take_profit_pct / 100), 2)
            stop_loss = round(price * (1 - exit_cfg.stop_loss_pct / 100), 2)
        else:
            take_profit = round(price * (1 - exit_cfg.take_profit_pct / 100), 2)
            stop_loss = round(price * (1 + exit_cfg.stop_loss_pct / 100), 2)

        contract = self._get_contract(symbol)
        if not contract:
            logger.error(f"No contract found for {symbol}")
            return None

        # Place market order for entry
        order = MarketOrder(side, quantity)
        trade = self.ib.placeOrder(contract, order)
        await self._wait_for_fill(trade)

        fill_price = trade.orderStatus.avgFillPrice or price

        pos = Position(
            symbol=symbol,
            strategy_name=strategy.name,
            side=side,
            quantity=quantity,
            entry_price=fill_price,
            take_profit=take_profit,
            stop_loss=stop_loss,
            entry_time=datetime.now(),
            current_price=fill_price,
            ib_order_id=trade.order.orderId,
        )
        self.portfolio.add_position(pos)
        logger.info(
            f"[{strategy.name}] Entered {side} {quantity} {symbol} @ {fill_price:.2f} "
            f"| TP={take_profit:.2f} SL={stop_loss:.2f}"
        )
        return pos

    async def close_position(self, position: Position, reason: str) -> float:
        """Place a market exit order and close the position in the portfolio."""
        contract = self._get_contract(position.symbol)
        exit_side = "SELL" if position.side == "BUY" else "BUY"
        order = MarketOrder(exit_side, position.quantity)

        exit_price = position.current_price
        if contract:
            trade = self.ib.placeOrder(contract, order)
            await self._wait_for_fill(trade)
            exit_price = trade.orderStatus.avgFillPrice or exit_price

        self.portfolio.close_position(position, exit_price, reason)
        return exit_price

    async def _wait_for_fill(self, trade, timeout: float = 10.0):
        """Wait up to `timeout` seconds for an order to fill (paper trading fills near-instant)."""
        import asyncio
        elapsed = 0.0
        while not trade.isDone() and elapsed < timeout:
            await asyncio.sleep(0.5)
            elapsed += 0.5

    def _get_contract(self, symbol: str):
        # Contracts are stored in market_data; order_manager receives them via the engine
        return self._contracts.get(symbol)

    def register_contracts(self, contracts: dict):
        self._contracts = contracts
