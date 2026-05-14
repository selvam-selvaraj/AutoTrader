import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml

logger = logging.getLogger("autotrade.strategy_loader")


@dataclass
class IndicatorSpec:
    indicator: str
    period: Optional[int] = None


@dataclass
class Condition:
    type: str                          # cross | threshold | compare
    fast: Optional[dict] = None        # for cross
    slow: Optional[dict] = None        # for cross
    direction: Optional[str] = None    # for cross: above | below
    indicator: Optional[dict] = None   # for threshold
    operator: Optional[str] = None     # for threshold/compare: gt|lt|gte|lte|eq
    value: Optional[float] = None      # for threshold
    left: Optional[dict] = None        # for compare
    right: Optional[dict] = None       # for compare


@dataclass
class EntryConfig:
    side: str = "BUY"
    conditions: list[dict] = field(default_factory=list)


@dataclass
class ExitConfig:
    take_profit_pct: float = 2.0
    stop_loss_pct: float = 1.0
    trailing_stop_pct: Optional[float] = None
    conditions: list[dict] = field(default_factory=list)


@dataclass
class RiskConfig:
    max_position_value: float = 10000
    max_concurrent_per_symbol: int = 1
    profit_loss_ratio: float = 2.0


@dataclass
class Strategy:
    name: str
    description: str
    enabled: bool
    timeframe: str
    stocks: list[str]
    entry: EntryConfig
    exit: ExitConfig
    risk: RiskConfig
    source_file: str = ""


def _parse_exit(raw: dict) -> ExitConfig:
    return ExitConfig(
        take_profit_pct=raw.get("take_profit_pct", 2.0),
        stop_loss_pct=raw.get("stop_loss_pct", 1.0),
        trailing_stop_pct=raw.get("trailing_stop_pct"),
        conditions=raw.get("conditions") or [],
    )


def _parse_risk(raw: dict) -> RiskConfig:
    return RiskConfig(
        max_position_value=raw.get("max_position_value", 10000),
        max_concurrent_per_symbol=raw.get("max_concurrent_per_symbol", 1),
        profit_loss_ratio=raw.get("profit_loss_ratio", 2.0),
    )


class StrategyLoader:
    def __init__(self, strategies_dir: Path):
        self.dir = strategies_dir

    def load_all(self) -> list[Strategy]:
        strategies = []
        for path in sorted(self.dir.glob("*.yaml")):
            try:
                strategy = self._load_file(path)
                strategies.append(strategy)
                logger.info(f"Loaded strategy: {strategy.name} ({'enabled' if strategy.enabled else 'disabled'})")
            except Exception as e:
                logger.error(f"Failed to load {path.name}: {e}")
        return strategies

    def _load_file(self, path: Path) -> Strategy:
        with open(path, "r") as f:
            raw = yaml.safe_load(f)

        entry_raw = raw.get("entry", {})
        return Strategy(
            name=raw["name"],
            description=raw.get("description", ""),
            enabled=raw.get("enabled", True),
            timeframe=raw.get("timeframe", "5m"),
            stocks=raw.get("stocks") or [],
            entry=EntryConfig(
                side=entry_raw.get("side", "BUY").upper(),
                conditions=entry_raw.get("conditions") or [],
            ),
            exit=_parse_exit(raw.get("exit", {})),
            risk=_parse_risk(raw.get("risk", {})),
            source_file=str(path),
        )
