# Binance Futures Testnet Trading Bot

A clean, production-grade Python CLI application for placing orders on the **Binance USDT-M Futures Testnet**.

Supports **MARKET**, **LIMIT**, and **STOP_MARKET** orders with structured logging, robust error handling, and a well-layered codebase.

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py          # Binance REST client (HMAC signing, retries, HTTP)
│   ├── orders.py          # Order placement logic + console output formatting
│   ├── validators.py      # Input validation (symbol, side, type, qty, price)
│   └── logging_config.py  # Structured logging (file + console handlers)
├── cli.py                 # CLI entry point (argparse subcommands)
├── logs/                  # Auto-created; daily log files land here
├── README.md
└── requirements.txt
```

---

## Setup

### 1. Clone / download the project

```bash
git clone <repo-url>
cd trading_bot
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate        # macOS / Linux
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Get Binance Futures Testnet credentials

1. Visit [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Log in with GitHub or register a new account.
3. Navigate to **API Management** and generate a key pair.

### 5. Set environment variables

```bash
export BINANCE_API_KEY="your_api_key_here"
export BINANCE_API_SECRET="your_api_secret_here"
```

On **Windows (PowerShell)**:
```powershell
$env:BINANCE_API_KEY = "your_api_key_here"
$env:BINANCE_API_SECRET = "your_api_secret_here"
```

Alternatively, create a `.env` file and load it with `python-dotenv` (not bundled; see Assumptions below).

---

## How to Run

All commands go through `cli.py`. Run `python cli.py --help` to see top-level help.

### Place a MARKET order

```bash
# BUY 0.001 BTC at market price
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

# SELL 0.01 ETH at market price
python cli.py place --symbol ETHUSDT --side SELL --type MARKET --quantity 0.01
```

### Place a LIMIT order

```bash
# SELL 0.001 BTC with a limit price of 96 000 USDT (GTC)
python cli.py place --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 96000

# BUY 0.01 ETH with a limit price of 1 600 USDT, immediate-or-cancel
python cli.py place --symbol ETHUSDT --side BUY --type LIMIT --quantity 0.01 --price 1600 --time-in-force IOC
```

### Place a STOP_MARKET order (bonus order type)

```bash
# Stop-loss: sell 0.001 BTC if price drops to 90 000, reduce-only
python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET \
    --quantity 0.001 --stop-price 90000 --reduce-only
```

### Check account balance

```bash
python cli.py account
```

### List open orders

```bash
# All symbols
python cli.py open-orders

# Filtered by symbol
python cli.py open-orders --symbol BTCUSDT
```

### Verbose / debug output

```bash
python cli.py --log-level DEBUG place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

---

## Sample Output

**MARKET order:**
```
────────────────────────────────────────────────────
  📋  MARKET ORDER REQUEST
────────────────────────────────────────────────────
  Symbol               BTCUSDT
  Side                 BUY
  Type                 MARKET
  Quantity             0.001
  Reduce Only          False
────────────────────────────────────────────────────

════════════════════════════════════════════════════
  ✅  ORDER SUCCESS
════════════════════════════════════════════════════
  Order Id             4305963058
  Symbol               BTCUSDT
  Side                 BUY
  Type                 MARKET
  Status               FILLED
  Orig Qty             0.001
  Executed Qty         0.001
  Avg Price            93412.4
════════════════════════════════════════════════════
```

---

## Logging

Logs are written to `logs/trading_bot_YYYYMMDD.log`. Each entry includes:

- ISO 8601 timestamp
- Log level
- Module name
- Structured message (params, response data, errors)

The file handler always captures `DEBUG` and above. The console handler respects `--log-level` (default `INFO`).

---

## CLI Reference

```
usage: trading_bot [-h] [--log-level {DEBUG,INFO,WARNING,ERROR}] {place,account,open-orders} ...

Subcommands:
  place          Place a new order
  account        Show account balance summary
  open-orders    List open orders

place arguments:
  --symbol        Trading pair, e.g. BTCUSDT          [required]
  --side          BUY or SELL                          [required]
  --type          MARKET | LIMIT | STOP_MARKET         [required]
  --quantity      Order quantity in base asset units   [required]
  --price         Limit price (required for LIMIT)
  --stop-price    Stop trigger price (required for STOP_MARKET)
  --time-in-force GTC | IOC | FOK (default: GTC)
  --reduce-only   Flag: reduce-only order
```

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| Missing/empty env vars | Clear error message at startup, exit code 1 |
| Invalid CLI arguments | Validation errors printed with bullet list, exit code 1 |
| Binance API error (e.g. -2019 Margin Insufficient) | Code + message printed, logged, exit code 2 |
| Network timeout / connection error | Exception logged with retry context, exit code 3 |
| Non-JSON response | Logged and re-raised |

---

## Assumptions

1. **No `.env` file loading** — credentials are expected as shell environment variables. To add dotenv support, run `pip install python-dotenv` and add `from dotenv import load_dotenv; load_dotenv()` at the top of `cli.py`.
2. **USDT-M Futures only** — COIN-M futures use a different base URL and are not supported.
3. **Quantity precision** — the bot does not automatically round quantity/price to symbol-specific `LOT_SIZE` / `PRICE_FILTER` rules. If you receive a precision error, check the exchange info for your symbol.
4. **Testnet only** — switching to mainnet requires changing `BASE_URL` in `bot/client.py` to `https://fapi.binance.com`.
5. **Python 3.9+** recommended (uses `from __future__ import annotations` for compatibility down to 3.8).

---

## Requirements

```
requests>=2.31.0
urllib3>=2.0.0
```

No third-party Binance SDK is used — all API calls are made directly via `requests` with HMAC-SHA256 signing.
