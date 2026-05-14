from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api")

# These are injected by app.py at startup
_market_data = None
_engine = None
_portfolio = None
_performance = None
_broker = None


def init(market_data, engine, portfolio, performance, broker):
    global _market_data, _engine, _portfolio, _performance, _broker
    _market_data = market_data
    _engine = engine
    _portfolio = portfolio
    _performance = performance
    _broker = broker


@router.get("/stocks")
def get_stocks():
    prices = _market_data.all_prices()
    return [
        {"symbol": sym, "price": price}
        for sym, price in prices.items()
    ]


@router.get("/positions")
def get_positions():
    return [p.to_dict() for p in _portfolio.open_positions]


@router.get("/portfolio/summary")
def portfolio_summary():
    return {
        "open_positions": len(_portfolio.open_positions),
        "unrealized_pnl": round(_portfolio.total_unrealized_pnl(), 2),
        "realized_pnl": round(_portfolio.total_realized_pnl(), 2),
        "account": _broker.account_values() if _broker else {},
    }


@router.get("/strategies")
def get_strategies():
    return _engine.strategies_status()


@router.post("/strategies/{name}/toggle")
def toggle_strategy(name: str):
    try:
        enabled = _engine.toggle_strategy(name)
        return {"name": name, "enabled": enabled}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/performance")
def get_performance():
    return {
        "overall": _performance.summary(),
        "by_strategy": _performance.by_strategy(),
    }


@router.get("/trades")
def get_trades(limit: int = 50):
    return _performance.recent_trades(limit)


@router.get("/signals")
def get_signals(limit: int = 50):
    return _engine.recent_signals(limit)
