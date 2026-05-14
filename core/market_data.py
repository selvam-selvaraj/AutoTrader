import asyncio
import logging
from datetime import datetime
from typing import Optional

import pandas as pd
from ib_insync import IB, Stock, util

logger = logging.getLogger("autotrade.market_data")

TIMEFRAME_TO_BAR_SIZE = {
    "1m":  "1 min",
    "5m":  "5 mins",
    "15m": "15 mins",
    "30m": "30 mins",
    "1h":  "1 hour",
    "1d":  "1 day",
}

TIMEFRAME_TO_DURATION = {
    "1m":  "1 D",
    "5m":  "2 D",
    "15m": "5 D",
    "30m": "10 D",
    "1h":  "30 D",
    "1d":  "1 Y",
}


class MarketDataManager:
    def __init__(self, ib: IB):
        self.ib = ib
        # symbol -> timeframe -> DataFrame(open, high, low, close, volume, date)
        self._bars: dict[str, dict[str, pd.DataFrame]] = {}
        # symbol -> current live price
        self._prices: dict[str, float] = {}
        # symbol -> contract
        self._contracts: dict[str, Stock] = {}
        self._tickers: dict[str, object] = {}

    async def initialize(self, watchlist: list[dict], timeframes: set[str]):
        """Qualify contracts and fetch initial historical data."""
        self.ib.reqMarketDataType(3)  # 3 = delayed (free), avoids subscription error 10089
        for stock_cfg in watchlist:
            symbol = stock_cfg["symbol"]
            contract = Stock(
                symbol,
                stock_cfg.get("exchange", "SMART"),
                stock_cfg.get("currency", "USD"),
            )
            qualified = await self.ib.qualifyContractsAsync(contract)
            if not qualified:
                logger.warning(f"Could not qualify contract for {symbol}")
                continue
            self._contracts[symbol] = qualified[0]
            self._bars[symbol] = {}

            for tf in timeframes:
                await self._fetch_history(symbol, tf)

            # Subscribe to live tick data
            ticker = self.ib.reqMktData(self._contracts[symbol], "", False, False)
            self._tickers[symbol] = ticker
            ticker.updateEvent += self._make_tick_handler(symbol)
            logger.info(f"Subscribed to live data for {symbol}")

    async def _fetch_history(self, symbol: str, timeframe: str):
        bar_size = TIMEFRAME_TO_BAR_SIZE.get(timeframe, "5 mins")
        duration = TIMEFRAME_TO_DURATION.get(timeframe, "2 D")
        try:
            bars = await self.ib.reqHistoricalDataAsync(
                self._contracts[symbol],
                endDateTime="",
                durationStr=duration,
                barSizeSetting=bar_size,
                whatToShow="TRADES",
                useRTH=True,
                formatDate=1,
            )
            if bars:
                df = util.df(bars)[["date", "open", "high", "low", "close", "volume"]]
                df = df.set_index("date")
                self._bars[symbol][timeframe] = df
                logger.debug(f"Fetched {len(df)} bars for {symbol} [{timeframe}]")
        except Exception as e:
            logger.error(f"History fetch failed for {symbol} [{timeframe}]: {e}")

    def _make_tick_handler(self, symbol: str):
        def on_tick(ticker):
            price = ticker.last or ticker.close or ticker.bid or 0.0
            if price > 0:
                self._prices[symbol] = price
        return on_tick

    async def refresh_history(self, symbol: str, timeframe: str):
        """Re-fetch historical bars (call before strategy scan)."""
        await self._fetch_history(symbol, timeframe)

    def get_bars(self, symbol: str, timeframe: str) -> Optional[pd.DataFrame]:
        return self._bars.get(symbol, {}).get(timeframe)

    def get_price(self, symbol: str) -> float:
        return self._prices.get(symbol, 0.0)

    def all_prices(self) -> dict[str, float]:
        return dict(self._prices)

    def symbols(self) -> list[str]:
        return list(self._contracts.keys())
