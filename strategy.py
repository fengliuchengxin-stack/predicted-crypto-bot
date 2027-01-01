"""Pure, deterministic risk and trend rules for the paper trading bot."""
from dataclasses import dataclass
from math import isfinite, log, sqrt

SYMBOLS = ("BTC", "ETH", "SOL")
MAX_GROSS = 0.80
MAX_SINGLE = 0.40
MAX_ORDER = 0.03  # finer pacing: a single 40% leg splits into >=14 orders
STOP_PCT = 0.03
DAILY_BRAKE = 0.02
VOL_CAP_DAILY = 0.035
TARGET_FILLS = 14
MIN_TRADE = 0.03


@dataclass(frozen=True)
class Account:
    equity: float
    day_open_equity: float
    positions: dict | None = None  # signed fractions of equity
    avg_cost: dict | None = None   # symbol -> average entry price
    fills: int = 0
    hours_left: float = 24.0


def sma(values, period):
    if period <= 0 or len(values) < period:
        return None
    return sum(values[-period:]) / period


def realised_vol_daily(closes):
    """Population stddev of the latest 24 hourly log returns."""
    if len(closes) < 25 or any(x <= 0 or not isfinite(x) for x in closes[-25:]):
        return None
    returns = [log(closes[i] / closes[i - 1]) for i in range(len(closes) - 24, len(closes))]
    mean = sum(returns) / len(returns)
    return sqrt(sum((x - mean) ** 2 for x in returns) / len(returns) * 24)


def trend_weight(closes):
    """Return 1, .5, or 0 based on close and 48h SMA vs 200h SMA.

    The 1% band is a neutral hysteresis region. Callers may pass the
    previous regime to `trend_signal` when they need stateful hysteresis.
    """
    if len(closes) < 200:
        return 0.0
    price, fast, slow = closes[-1], sma(closes, 48), sma(closes, 200)
    if price > slow * 1.01 and fast > slow * 1.01:
        return 1.0
    if price < slow * 0.99 and fast < slow * 0.99:
        return 0.0
    return 0.5


def trend_signal(closes, previous=0.5):
    """Hysteretic regime: retain prior binary regime inside the 1% band."""
    if len(closes) < 200:
        return 0.0
    price, fast, slow = closes[-1], sma(closes, 48), sma(closes, 200)
    if price > slow * 1.01 and fast > slow * 1.01:
        return 1.0
    if price < slow * 0.99 and fast < slow * 0.99:
        return 0.0
    return 1.0 if previous >= 1.0 else 0.0


def target_weights(history, acct, previous_signals=None):
    """Purely compute long/flat targets from hourly histories and account."""
    positions, costs = acct.positions or {}, acct.avg_cost or {}
    if acct.equity <= 0:
        return {s: 0.0 for s in SYMBOLS}
    if acct.day_open_equity > 0 and acct.equity <= acct.day_open_equity * (1 - DAILY_BRAKE):
        return {s: 0.0 for s in SYMBOLS}
    raw = {}
    previous_signals = previous_signals or {}
    for symbol in SYMBOLS:
        closes = history.get(symbol) or []
        signal = trend_signal(closes, previous_signals.get(symbol, 0.5))
        weight = signal * MAX_SINGLE
        vol = realised_vol_daily(closes)
        if vol is not None and vol > VOL_CAP_DAILY:
            weight *= 0.5
        cost = costs.get(symbol)
        if positions.get(symbol, 0) > 0 and cost and closes and closes[-1] <= cost * (1 - STOP_PCT):
            weight = 0.0
        raw[symbol] = min(weight, MAX_SINGLE)
    gross = sum(raw.values())
    if gross > MAX_GROSS:
        raw = {symbol: w * MAX_GROSS / gross for symbol, w in raw.items()}
    return raw


def order_intents(targets, acct):
    """Generate bounded rebalance deltas; pacing never creates exposure."""
    positions = acct.positions or {}
    intents = []
    for symbol in SYMBOLS:
        target = max(0.0, min(MAX_SINGLE, float(targets.get(symbol, 0.0))))
        delta = target - positions.get(symbol, 0.0)
        split = False
        while abs(delta) > MAX_ORDER + 1e-12:
            step = MAX_ORDER if delta > 0 else -MAX_ORDER
            intents.append((symbol, step))
            delta -= step
            split = True
        if abs(delta) >= MIN_TRADE or (split and abs(delta) > 1e-12):
            intents.append((symbol, delta))
    remaining = max(0, TARGET_FILLS - acct.fills)
    if remaining and acct.hours_left > 0 and not intents:
        # A non-churning target-preserving fill schedule can only be
        # satisfied with real rebalances; when flat or aligned, report no
        # trade instead of fabricating an exposure-changing “pace” order.
        return []
    return intents
