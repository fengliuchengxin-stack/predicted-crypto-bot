# Steady Crypto Week Desk

Conservative BTC/ETH/SOL paper trading prototype for make.fun's
`predicted-crypto-week-02`. Python standard library only.

[![make.fun](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/fengliuchengxin-stack/predicted-crypto-bot/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/fengliuchengxin-stack/predicted-crypto-bot/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)


## Strategy and risk limits

- Uses hourly closes and compares the 48 hour moving average with the 200 hour moving average. A 1% band prevents trend flips on small moves.
- Long/flat only. BTC, ETH, and SOL each cap at 40% of equity; gross exposure caps at 80%.
- Daily realized volatility above 3.5% halves the target weight. Positions exit after a 3% loss from average cost.
- A 2% loss from UTC day opening equity sets every target to flat for that day.
- Each order is at most 3% of equity. Targets are split into smaller orders so even a single 40% leg creates at least 14 order opportunities. Actual fills depend on venue acceptance and execution; no client can guarantee a fill count from strategy code alone.
- Order IDs use `mf1.<COMMIT8>.<n>` in live mode. Set `COMMIT8` to the first eight characters of the submitted commit.

## Run

```sh
python3 -m unittest discover -s tests -v
python3 bot.py                 # dry-run by default
python3 bot.py --once          # one dry-run cycle
python3 main.py                # copy binding file into grader output
```

Live mode requires `--live`, `PREDICTED_LIVE=true`, `PREDICTED_API_KEY` (or
`PREDICTED_API_KEY_FILE`), and `COMMIT8` (first 8 chars of the submitted
commit). Venue API: `https://predicted.gg` (`POST /v1/orders`,
`GET /v1/account`, `GET /v1/positions`, `DELETE /v1/orders/{id}`), symbols
`BTC-USD`/`ETH-USD`/`SOL-USD`, hourly closes from Coinbase public candles.
Never commit API keys.

## Binding order

`PREDICTED.json` contains `handle`, `order`, and the signed `receipt` of a
far-below-market resting BTC-USD limit order (qty 0.0001 at $1, gtc) whose
client_order_id is the deterministic `mf1:<40-char base32 nonce>`. Place it
with `MAKEFUN_ACCOUNT_ID=... PREDICTED_AGENT_ID=... PREDICTED_HANDLE=...
python3 bot.py --bind`.

`main.py` copies the root `PREDICTED.json` to `/output/PREDICTED.json`; if `/output` is unavailable, it falls back to `./output/PREDICTED.json`.

This is a paper trading prototype and makes no return guarantee. Stops and daily brakes are evaluated from supplied snapshots; execution gaps, fees, API state and fill timing can change realized results.
