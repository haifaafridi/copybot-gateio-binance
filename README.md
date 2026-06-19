# CopyBot — Gate.io → Binance Futures Copy Trading Bot

Automatically mirrors trades from a Gate.io lead trader to your 
Binance Futures account in near real-time.

## Architecture
```text
Gate.io Leaderboard (lead trader)
│
├── WebSocket stream (BTC/ETH/SOL live trades → buffer)
└── REST polling every 2s (trade history → signal detection)
│
Signal Engine
(proportional sizing)
│
Binance Futures API
(market order execution)
```
## Requirements

- Python 3.10+
- Binance account with Futures enabled
- Gate.io account (for session cookie)

## Installation

```bash
git clone <your-repo>
cd copybot
python -m venv venv
venv\Scripts\activate        # Windows
pip install ccxt websockets requests python-dotenv aiohttp
```

## Configuration

Create `config/.env`:
BINANCE_API_KEY=your_key
BINANCE_API_SECRET=your_secret
GATEIO_COOKIE=your_browser_cookie
GATEIO_CSRF=your_csrf_token
GATEIO_REFERER=https://www.gate.com/copytrading/trader/futures/1851

Set your capital in `config/settings.py`:
```python
MY_CAPITAL = 500    # your Binance futures balance in USD
```

## Usage

```bash
# Start with a specific trader in demo mode (safe, no real money)
python main.py --trader 1851 --mode demo

# Start in live mode (real money)
python main.py --trader 1851 --mode live
```

## Live Commands (type while bot is running)

| Command | Action |
|---|---|
| `trader <id>` | Switch to a different lead trader instantly |
| `stats` | Show full performance report |
| `stop` | Graceful shutdown |

## Switching Traders

While the bot runs, type:
trader 26269
The bot will:
1. Load the new trader's profile and AUM
2. Recalculate proportional sizing ratio
3. Auto-detect their top contracts
4. Restart WebSocket for new contracts
All without restarting.

## How Signals Are Detected

1. **Layer 1** — Poll `last_trade_time` from trader detail endpoint every 2s
2. **Layer 2** — Poll trade history endpoint for exact trade data
3. When a new trade is found: market, direction, size, price are all known
4. Signal engine calculates proportional size
5. Market order fires on Binance

## Proportional Sizing
your_size = (your_capital / trader_capital) × their_trade_size

Example:
- Your capital: $5,000
- Trader capital: $470,000  
- Ratio: 1.06%
- Their trade: $200,000 → Your trade: $2,127

Binance minimum order is $50 — trades below this are bumped to $50.

## Latency

| Stage | Typical time |
|---|---|
| Trade detection (poll interval) | 0–2 seconds |
| Signal processing | <10ms |
| Binance order execution | 200–800ms |
| **Total end-to-end** | **~1–3 seconds** |

## Project Structure

```text
copybot/
├── main.py                 ← entry point, CLI args
├── core/
│   ├── bot.py              ← main bot orchestrator
│   └── signal_engine.py    ← proportional sizing + order builder
├── exchange/
│   ├── binance_client.py   ← Binance Futures API
│   ├── gateio_ws.py        ← Gate.io WebSocket listener
│   └── trader_monitor.py   ← Gate.io polling + signal detection
├── config/
│   ├── settings.py         ← trader ID, capital, contracts
│   └── .env                ← API keys and cookies (not committed)
├── tests/                  ← phase-by-phase test scripts
└── logs/                   ← bot activity logs
```

## VPS Deployment

```bash
# Install screen for persistent sessions
sudo apt install screen

# Start bot in persistent session
screen -S copybot
python main.py --trader 1851 --mode live

# Detach: Ctrl+A then D
# Reattach: screen -r copybot
```