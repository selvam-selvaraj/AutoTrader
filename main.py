#!/usr/bin/env python3
"""AutoTrade — Automated trading using Interactive Brokers (paper or live)."""
import asyncio
import logging
import sys
from pathlib import Path

import yaml
import uvicorn
from ib_insync import IB

from core.broker import IBKRBroker
from core.market_data import MarketDataManager
from core.strategy_loader import StrategyLoader
from core.strategy_engine import StrategyEngine
from core.order_manager import OrderManager
from core.portfolio import Portfolio
from core.performance import PerformanceTracker
from api.app import create_app
from api.websocket import WSManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/autotrade.log"),
    ],
)
logger = logging.getLogger("autotrade")


def load_config() -> dict:
    with open("config/settings.yaml") as f:
        return yaml.safe_load(f)


async def main():
    cfg = load_config()
    ibkr_cfg = cfg["ibkr"]
    app_cfg = cfg["app"]
    watchlist = cfg["stocks"]["watchlist"]

    # --- Instantiate core components ---
    ib = IB()
    portfolio = Portfolio()
    performance = PerformanceTracker()
    ws_manager = WSManager()
    market_data = MarketDataManager(ib)
    order_manager = OrderManager(ib, portfolio)
    broker = IBKRBroker(
        ib,
        ibkr_cfg["host"],
        ibkr_cfg["port"],
        ibkr_cfg["client_id"],
        account=ibkr_cfg.get("account", ""),
    )

    # Wire WS broadcast into the engine
    async def on_event(event_type: str, data):
        await ws_manager.broadcast(event_type, data)
        # Broadcast price updates every price-tick loop
        await ws_manager.broadcast("prices", market_data.all_prices())

    engine = StrategyEngine(
        market_data=market_data,
        order_manager=order_manager,
        portfolio=portfolio,
        performance=performance,
        on_update=on_event,
    )

    # --- Connect to IBKR ---
    try:
        await broker.connect()
    except Exception as e:
        logger.error(f"Failed to connect to IBKR: {e}")
        logger.error("Make sure TWS or IB Gateway is running and API connections are enabled.")
        sys.exit(1)

    # --- Load strategies ---
    strategy_loader = StrategyLoader(Path("strategies"))
    strategies = strategy_loader.load_all()
    if not strategies:
        logger.warning("No strategies found in strategies/ folder.")
    engine.load(strategies)

    # --- Collect required timeframes and initialize market data ---
    timeframes = {s.timeframe for s in strategies} or {"5m"}
    order_manager.register_contracts({})  # will be filled after initialization
    await market_data.initialize(watchlist, timeframes)
    order_manager.register_contracts(market_data._contracts)

    # --- Build FastAPI app ---
    app = create_app(
        market_data=market_data,
        engine=engine,
        portfolio=portfolio,
        performance=performance,
        broker=broker,
        ws_manager=ws_manager,
    )

    # --- Start uvicorn in the same event loop ---
    server_config = uvicorn.Config(
        app,
        host=app_cfg["host"],
        port=app_cfg["port"],
        loop="none",
        log_level="warning",
    )
    server = uvicorn.Server(server_config)

    logger.info(f"AutoTrade running. Dashboard: http://{app_cfg['host']}:{app_cfg['port']}")
    logger.info("Press Ctrl+C to stop.")

    # --- Price broadcast loop (every 2 seconds) ---
    async def price_broadcast():
        while True:
            await asyncio.sleep(2)
            prices = market_data.all_prices()
            if prices:
                await ws_manager.broadcast("prices", prices)
                await ws_manager.broadcast(
                    "positions", [p.to_dict() for p in portfolio.open_positions]
                )

    try:
        await asyncio.gather(
            engine.run(),
            server.serve(),
            price_broadcast(),
        )
    except asyncio.CancelledError:
        pass
    except KeyboardInterrupt:
        pass
    finally:
        logger.info("Shutting down...")
        await broker.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("AutoTrade stopped.")
