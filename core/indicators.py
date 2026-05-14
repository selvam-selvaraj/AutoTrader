import pandas as pd
import pandas_ta as ta
from typing import Optional


def _col(df: pd.DataFrame, name: str, period: Optional[int] = None, **kwargs) -> pd.Series:
    """Compute a single indicator series from a OHLCV dataframe."""
    name = name.upper()

    if name == "SMA":
        return ta.sma(df["close"], length=period)
    if name == "EMA":
        return ta.ema(df["close"], length=period)
    if name == "RSI":
        return ta.rsi(df["close"], length=period or 14)
    if name == "VWAP":
        return ta.vwap(df["high"], df["low"], df["close"], df["volume"])
    if name == "MACD":
        # Returns the MACD line
        result = ta.macd(df["close"])
        return result.iloc[:, 0] if result is not None else pd.Series(dtype=float)
    if name == "ATR":
        return ta.atr(df["high"], df["low"], df["close"], length=period or 14)
    if name == "BB_UPPER":
        bb = ta.bbands(df["close"], length=period or 20)
        return bb.iloc[:, 2] if bb is not None else pd.Series(dtype=float)
    if name == "BB_LOWER":
        bb = ta.bbands(df["close"], length=period or 20)
        return bb.iloc[:, 0] if bb is not None else pd.Series(dtype=float)
    if name == "CLOSE":
        return df["close"]
    if name == "VOLUME":
        return df["volume"]

    raise ValueError(f"Unknown indicator: {name}")


def compute(df: pd.DataFrame, indicator_spec: dict) -> pd.Series:
    """Compute indicator from a spec dict like {name: 'SMA', period: 20}."""
    name = indicator_spec.get("indicator") or indicator_spec.get("name", "CLOSE")
    period = indicator_spec.get("period")
    return _col(df, name, period)


def evaluate_condition(df: pd.DataFrame, condition: dict) -> bool:
    """
    Evaluate a single condition on the latest bar.
    Returns True if the condition is satisfied.
    """
    if len(df) < 2:
        return False

    ctype = condition["type"]

    if ctype == "cross":
        fast = compute(df, condition["fast"])
        slow = compute(df, condition["slow"])
        direction = condition.get("direction", "above")

        if fast.isna().all() or slow.isna().all():
            return False

        prev_fast, curr_fast = fast.iloc[-2], fast.iloc[-1]
        prev_slow, curr_slow = slow.iloc[-2], slow.iloc[-1]

        if direction == "above":
            return prev_fast <= prev_slow and curr_fast > curr_slow
        else:  # below
            return prev_fast >= prev_slow and curr_fast < curr_slow

    if ctype == "threshold":
        series = compute(df, condition["indicator"])
        if series.isna().all():
            return False
        value = series.iloc[-1]
        threshold = condition["value"]
        op = condition.get("operator", "gt")

        return {
            "gt": value > threshold,
            "lt": value < threshold,
            "gte": value >= threshold,
            "lte": value <= threshold,
            "eq": abs(value - threshold) < 0.001,
        }.get(op, False)

    if ctype == "compare":
        left = compute(df, condition["left"])
        right = compute(df, condition["right"])
        if left.isna().all() or right.isna().all():
            return False
        op = condition.get("operator", "gt")
        l_val, r_val = left.iloc[-1], right.iloc[-1]

        return {
            "gt": l_val > r_val,
            "lt": l_val < r_val,
            "gte": l_val >= r_val,
            "lte": l_val <= r_val,
        }.get(op, False)

    return False


def latest_indicator_values(df: pd.DataFrame, conditions: list[dict]) -> dict:
    """Return a dict of indicator name -> latest value for display purposes."""
    result = {}
    seen = set()
    for cond in conditions:
        for spec_key in ("fast", "slow", "indicator", "left", "right"):
            spec = cond.get(spec_key)
            if not spec or not isinstance(spec, dict):
                continue
            name = spec.get("indicator") or spec.get("name", "")
            period = spec.get("period", "")
            key = f"{name}({period})" if period else name
            if key not in seen:
                seen.add(key)
                try:
                    result[key] = round(float(compute(df, spec).iloc[-1]), 4)
                except Exception:
                    result[key] = None
    return result
