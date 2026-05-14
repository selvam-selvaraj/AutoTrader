# Writing Strategies

Each `.yaml` file in this folder is a self-contained trading strategy.

## File structure

```yaml
name: "Strategy Display Name"
description: "What this strategy does"
enabled: true          # true or false — toggle without deleting

timeframe: "5m"        # 1m | 5m | 15m | 30m | 1h | 1d
stocks: []             # empty = use global watchlist from config/settings.yaml
                       # or specify overrides: ["AAPL", "MSFT"]

entry:
  side: "BUY"          # BUY or SELL (short)
  conditions:
    - ...              # ALL conditions must be true to trigger entry

exit:
  take_profit_pct: 2.0    # exit when position gains this %
  stop_loss_pct: 1.0      # exit when position loses this %
  trailing_stop_pct: null # null = disabled; number = trailing stop %
  conditions:
    - ...              # optional: additional exit conditions (ANY triggers exit)

risk:
  max_position_value: 10000    # max USD value per trade
  max_concurrent_per_symbol: 1 # max open positions per symbol for this strategy
  profit_loss_ratio: 2.0       # informational only
```

## Condition types

### Cross (indicator crosses another indicator)
```yaml
- type: "cross"
  fast:
    indicator: "SMA"   # SMA | EMA | RSI | MACD | VWAP | BB_UPPER | BB_LOWER
    period: 20
  slow:
    indicator: "SMA"
    period: 50
  direction: "above"   # above or below
```

### Threshold (indicator vs a fixed value)
```yaml
- type: "threshold"
  indicator:
    name: "RSI"
    period: 14
  operator: "lt"       # lt | gt | lte | gte | eq
  value: 30
```

### Compare (indicator vs another indicator)
```yaml
- type: "compare"
  left:
    indicator: "EMA"
    period: 9
  right:
    indicator: "EMA"
    period: 21
  operator: "gt"
```

## Supported indicators

| Name       | Period needed | Description                      |
|------------|---------------|----------------------------------|
| SMA        | yes           | Simple Moving Average            |
| EMA        | yes           | Exponential Moving Average       |
| RSI        | yes (14)      | Relative Strength Index          |
| MACD       | no            | MACD line (12/26/9)              |
| VWAP       | no            | Volume Weighted Average Price    |
| BB_UPPER   | yes (20)      | Bollinger Upper Band             |
| BB_LOWER   | yes (20)      | Bollinger Lower Band             |
| ATR        | yes (14)      | Average True Range               |
| CLOSE      | no            | Closing price                    |
| VOLUME     | no            | Volume                           |
