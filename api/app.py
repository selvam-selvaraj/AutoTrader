import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from api import routes
from api.websocket import WSManager

logger = logging.getLogger("autotrade.api")


def create_app(market_data, engine, portfolio, performance, broker, ws_manager: WSManager) -> FastAPI:
    app = FastAPI(title="AutoTrade", docs_url=None)

    routes.init(market_data, engine, portfolio, performance, broker)
    app.include_router(routes.router)

    ui_dir = Path(__file__).parent.parent / "ui"
    app.mount("/static", StaticFiles(directory=str(ui_dir)), name="static")

    @app.get("/")
    def index():
        return FileResponse(str(ui_dir / "index.html"))

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            # Send initial snapshot on connect
            await websocket.send_json({
                "type": "snapshot",
                "data": {
                    "prices": market_data.all_prices(),
                    "positions": [p.to_dict() for p in portfolio.open_positions],
                    "strategies": engine.strategies_status(),
                },
            })
            # Keep connection alive, listen for pings
            while True:
                await asyncio.wait_for(websocket.receive_text(), timeout=30)
        except (WebSocketDisconnect, asyncio.TimeoutError):
            pass
        finally:
            ws_manager.disconnect(websocket)

    return app
