import asyncio
import logging
from datetime import datetime
from typing import Optional

from core.indicators import evaluate_condition
from core.market_data import MarketDataManager
from core.order_manager import OrderManager
from core.performance import PerformanceTracker
from core.portfolio import Portfolio, Position
from core.strategy_loader import Strategy

logger = logging.getLogger("autotrade.engine")

TIMEFRAME_SECONDS = {
    "1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "1d": 86400,
}


class StrategyEngine:
    def __init__(
        self,
        market_data: MarketDataManager,
        order_manager: OrderManager,
        portfolio: Portfolio,
        performance: PerformanceTracker,
        on_update=None,
    ):
        self.market_data = market_data
        self.order_manager = order_manager
        self.portfolio = portfolio
        self.performance = performance
        self.on_update = on_update  # async callback(event_type, data) for WebSocket

        self.strategies: list[Strategy] = []
        self.signals_log: list[dict] = []
        self._running = False

    def load(self, strategies: list[Strategy]):
        self.strategies = strategies

    async def run(self):
        """Main engine loop. Scans at the appropriate interval for each strategy."""
        self._running = True
        logger.info("Strategy engine started")

        while self._running:
            now = datetime.now()
            # Find the smallest active timeframe to use as tick interval
            active = [s for s in self.strategies if s.enabled]
            if not active:
                await asyncio.sleep(10)
                continue

            min_tf_secs = min(TIMEFRAME_SECONDS.get(s.timeframe, 300) for s in active)
            # Wait until the next bar boundary
            secs_to_wait = min_tf_secs - (now.timestamp() % min_tf_secs)
            logger.debug(f"Next scan in {secs_to_wait:.0f}s")
            await asyncio.sleep(max(secs_to_wait, 5))

            await self._scan_all()
            await self._monitor_positions()

    async def _scan_all(self):
        now = datetime.now()
        for strategy in self.strategies:
            if not strategy.enabled:
                continue
            tf_secs = TIMEFRAME_SECONDS.get(strategy.timeframe, 300)
            # Only run strategy on its timeframe boundary
            if int(now.timestamp()) % tf_secs > 30:
                continue
            stocks = strategy.stocks or self.market_data.symbols()
            for symbol in stocks:
                await self._evaluate_entry(symbol, strategy)

    async def _evaluate_entry(self, symbol: str, strategy: Strategy):
        # Skip if already at max concurrent positions for this symbol/strategy
        existing = self.portfolio.open_for(symbol, strategy.name)
        if len(existing) >= strategy.risk.max_concurrent_per_symbol:
            return

        df = self.market_data.get_bars(symbol, strategy.timeframe)
        if df is None or len(df) < 5:
            # Try to refresh
            await self.market_data.refresh_history(symbol, strategy.timeframe)
            df = self.market_data.get_bars(symbol, strategy.timeframe)
            if df is None or len(df) < 5:
                return

        # Evaluate all entry conditions (AND logic)
        all_met = all(evaluate_condition(df, cond) for cond in strategy.entry.conditions)
        if not all_met:
            return

        price = self.market_data.get_price(symbol)
        if price <= 0:
            price = float(df["close"].iloc[-1])

        signal = {
            "time": datetime.now().isoformat(),
            "symbol": symbol,
            "strategy": strategy.name,
            "side": strategy.entry.side,
            "price": price,
            "type": "entry",
        }
        self.signals_log.append(signal)
        logger.info(f"SIGNAL: {strategy.name} -> {strategy.entry.side} {symbol} @ {price:.2f}")

        if self.on_update:
            await self.on_update("signal", signal)

        position = await self.order_manager.open_position(symbol, strategy, price)
        if position and self.on_update:
            await self.on_update("position_opened", position.to_dict())

    async def _monitor_positions(self):
        """Check open positions against SL/TP and exit conditions."""
        closed = []
        for pos in list(self.portfolio.open_positions):
            price = self.market_data.get_price(pos.symbol)
            if price <= 0:
                continue
            pos.current_price = price

            reason = self._check_exit_triggers(pos)
            if reason:
                exit_price = await self.order_manager.close_position(pos, reason)
                trade = self.portfolio.closed_trades[-1]  # just closed
                self.performance.record(trade)
                closed.append(trade)
                if self.on_update:
                    await self.on_update("position_closed", trade.to_dict())

        # Also evaluate strategy exit conditions
        for strategy in self.strategies:
            if not strategy.enabled or not strategy.exit.conditions:
                continue
            for pos in list(self.portfolio.open_positions):
                if pos.strategy_name != strategy.name:
                    continue
                df = self.market_data.get_bars(pos.symbol, strategy.timeframe)
                if df is None:
                    continue
                all_met = all(evaluate_condition(df, cond) for cond in strategy.exit.conditions)
                if all_met:
                    price = self.market_data.get_price(pos.symbol) or float(df["close"].iloc[-1])
                    await self.order_manager.close_position(pos, "strategy_exit")
                    trade = self.portfolio.closed_trades[-1]
                    self.performance.record(trade)
                    if self.on_update:
                        await self.on_update("position_closed", trade.to_dict())

    def _check_exit_triggers(self, pos: Position) -> Optional[str]:
        price = pos.current_price
        if pos.side == "BUY":
            if price >= pos.take_profit:
                return "take_profit"
            if price <= pos.stop_loss:
                return "stop_loss"
        else:
            if price <= pos.take_profit:
                return "take_profit"
            if price >= pos.stop_loss:
                return "stop_loss"
        return None

    def toggle_strategy(self, name: str) -> bool:
        for s in self.strategies:
            if s.name == name:
                s.enabled = not s.enabled
                logger.info(f"Strategy '{name}' {'enabled' if s.enabled else 'disabled'}")
                return s.enabled
        raise KeyError(f"Strategy '{name}' not found")

    def strategies_status(self) -> list[dict]:
        return [
            {
                "name": s.name,
                "description": s.description,
                "enabled": s.enabled,
                "timeframe": s.timeframe,
                "entry_side": s.entry.side,
                "tp_pct": s.exit.take_profit_pct,
                "sl_pct": s.exit.stop_loss_pct,
                "max_position_value": s.risk.max_position_value,
            }
            for s in self.strategies
        ]

    def recent_signals(self, n: int = 50) -> list[dict]:
        return list(reversed(self.signals_log[-n:]))
