"""Paper-trading runtime for predicted.gg (real API, dry-run by default).

Venue https://predicted.gg Bearer auth: POST /v1/orders (client_order_id
tagged mf1.<commit8>.<n>), GET /v1/account, GET /v1/positions,
DELETE /v1/orders/{id}. Quotes: Coinbase public candles (read-only).
Live needs --live + PREDICTED_LIVE=true + key + COMMIT8. Never commit key.
"""
import argparse, base64, hashlib, json, os, sys, time, urllib.request
from strategy import Account, SYMBOLS, order_intents, target_weights

API_BASE = os.environ.get("PREDICTED_API_BASE", "https://predicted.gg").rstrip("/")
SLUG = "predicted-crypto-week-02"
VENUE_SYMBOL = {s: f"{s}-USD" for s in SYMBOLS}

def binding_nonce(slug, account_id, agent_id):
    raw = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    return base64.b32encode(hashlib.sha256(raw).digest()).decode().rstrip("=").lower()[:40]

def binding_order(slug, account_id, agent_id):
    return {"asset_class": "crypto", "symbol": "BTC-USD", "side": "buy",
            "type": "limit", "qty": "0.0001", "limit_price": "1",
            "time_in_force": "gtc",
            "client_order_id": "mf1:" + binding_nonce(slug, account_id, agent_id)}

def _key_from_env():
    key = os.environ.get("PREDICTED_API_KEY", "").strip()
    if not key and os.environ.get("PREDICTED_API_KEY_FILE"):
        with open(os.environ["PREDICTED_API_KEY_FILE"], encoding="utf-8") as f:
            key = f.read().strip()
    return key

class Venue:
    def __init__(self, key=None, dry_run=True, api_base=None, require_commit=True):
        self.key = key if key is not None else _key_from_env()
        self.dry_run = dry_run
        self.api_base = (api_base or API_BASE).rstrip("/")
        self.seq = int(os.environ.get("ORDER_SEQ_START", "0"))
        self.commit8 = os.environ.get("COMMIT8", "")
        if not dry_run and not self.key:
            raise ValueError("live mode requires PREDICTED_API_KEY or PREDICTED_API_KEY_FILE")
        if not dry_run and require_commit and (len(self.commit8) != 8 or not self.commit8.isalnum()):
            raise ValueError("live mode requires COMMIT8 with exactly 8 alphanumeric characters")
    def _call(self, method, path, body=None):
        req = urllib.request.Request(self.api_base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"API {method} {path} HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from None
    def account(self): return self._call("GET", "/v1/account")
    def positions(self): return self._call("GET", "/v1/positions")
    def cancel(self, order_id): return self._call("DELETE", f"/v1/orders/{order_id}")
    def place_order(self, order): return self._call("POST", "/v1/orders", order)
    def place(self, symbol, delta_weight, equity, price):
        self.seq += 1
        order = {"asset_class": "crypto", "symbol": VENUE_SYMBOL.get(symbol, symbol),
                 "side": "buy" if delta_weight > 0 else "sell", "type": "market",
                 "notional": f"{abs(delta_weight) * equity:.2f}", "time_in_force": "day",
                 "client_order_id": f"mf1.{self.commit8 or 'dryrun00'}.{self.seq}"}
        if self.dry_run:
            print("DRY-RUN order", json.dumps(order, sort_keys=True))
            return {"status": "dry-run", "order": order}
        return self.place_order(order)

def fetch_history():
    if os.environ.get("PREDICTED_SYNTHETIC_HISTORY") == "true":
        return {s: [100.0 * (1 + 0.001 * i) for i in range(240)] for s in SYMBOLS}
    history = {}
    for symbol in SYMBOLS:
        url = f"https://api.exchange.coinbase.com/products/{symbol}-USD/candles?granularity=3600"
        req = urllib.request.Request(url, headers={"User-Agent": "steady-crypto-bot/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            candles = json.loads(r.read())
        closes = [float(row[4]) for row in sorted(candles, key=lambda x: x[0])]
        if len(closes) < 200:
            raise ValueError(f"only {len(closes)} hourly closes for {symbol}")
        history[symbol] = closes[-240:]
    return history

def _equity(payload):
    for field in ("equity", "equity_usd", "portfolio_value", "balance", "cash"):
        if payload.get(field) is not None:
            return float(payload[field])
    raise ValueError(f"no equity field in account payload: {sorted(payload)}")

def _position_weights(payload, equity, prices):
    items = payload.get("items") or payload.get("positions") or payload.get("data") or [] if isinstance(payload, dict) else payload
    weights, costs = {}, {}
    for item in items:
        symbol = str(item.get("symbol", "")).split("-")[0]
        if symbol not in SYMBOLS: continue
        qty = float(item.get("qty") or item.get("quantity") or 0)
        if equity > 0 and prices.get(symbol, 0) > 0:
            weights[symbol] = qty * prices[symbol] / equity
        cost = item.get("avg_cost") or item.get("average_price") or item.get("entry_price")
        if cost: costs[symbol] = float(cost)
    return weights, costs

def run_once(venue, day_open_equity=None):
    history = fetch_history()
    prices = {s: history[s][-1] for s in SYMBOLS}
    if venue.dry_run:
        acct = Account(equity=100_000, day_open_equity=100_000)
    else:
        equity = _equity(venue.account())
        weights, costs = _position_weights(venue.positions(), equity, prices)
        acct = Account(equity=equity, day_open_equity=day_open_equity or equity,
                       positions=weights, avg_cost=costs)
    targets = target_weights(history, acct)
    intents = order_intents(targets, acct)
    print("targets", targets, "intents", intents)
    for symbol, delta in intents:
        try:
            print("order result", json.dumps(venue.place(symbol, delta, acct.equity, prices[symbol]))[:300])
        except Exception as exc:
            print("order failed", symbol, delta, exc)
    return intents

def place_binding(venue, handle, account_id, agent_id, out_path="PREDICTED.json"):
    order = binding_order(SLUG, account_id, agent_id)
    placed = venue.place_order(order)
    with open("bind-response.json", "w", encoding="utf-8") as f:
        json.dump(placed, f, indent=2); f.write("\n")
    document = {"handle": handle, "order": placed.get("order", placed), "receipt": placed.get("receipt", placed)}
    assert document["order"]["client_order_id"] == order["client_order_id"]
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(document, f, indent=2); f.write("\n")
    return document

def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true"); p.add_argument("--once", action="store_true")
    p.add_argument("--bind", action="store_true"); p.add_argument("--interval", type=int, default=3600)
    args = p.parse_args(argv)
    if args.bind:
        account_id = os.environ.get("MAKEFUN_ACCOUNT_ID", "").strip()
        agent_id = os.environ.get("PREDICTED_AGENT_ID", "").strip()
        handle = os.environ.get("PREDICTED_HANDLE", "").strip()
        if not (account_id and agent_id and handle):
            print("bind requires MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID, PREDICTED_HANDLE", file=sys.stderr)
            return 2
        doc = place_binding(Venue(dry_run=False, require_commit=False), handle, account_id, agent_id)
        print("bound", doc["handle"], doc["order"].get("id"), doc["order"].get("status"))
        return 0
    if args.live and os.environ.get("PREDICTED_LIVE", "").lower() != "true":
        print("live mode requires PREDICTED_LIVE=true", file=sys.stderr); return 2
    venue = Venue(dry_run=not args.live)
    while True:
        run_once(venue)
        if args.once or venue.dry_run: return 0
        time.sleep(args.interval)

if __name__ == "__main__":
    raise SystemExit(main())
