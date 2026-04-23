#!/usr/bin/env python3
"""
Binance Futures Testnet Trading Bot — CLI entry point.

Usage examples:
  python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
  python cli.py place --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 90000
  python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 85000 --reduce-only
  python cli.py account
  python cli.py open-orders --symbol BTCUSDT
"""

from __future__ import annotations

import argparse
import sys

from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.logging_config import setup_logging, get_logger
from bot.orders import place_market_order, place_limit_order, place_stop_market_order
from bot.validators import validate_all


def cmd_place(args: argparse.Namespace, client: BinanceFuturesClient, logger) -> int:
    """Validate inputs then dispatch to the appropriate order function."""
    try:
        params = validate_all(
            symbol=args.symbol,
            side=args.side,
            order_type=args.type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
        )
    except ValueError as exc:
        print(f"\n🚫  Input validation error:\n{exc}\n", file=sys.stderr)
        logger.error("Validation error: %s", exc)
        return 1

    symbol      = params["symbol"]
    side        = params["side"]
    order_type  = params["order_type"]
    quantity    = params["quantity"]
    price       = params["price"]
    stop_price  = params["stop_price"]
    reduce_only = args.reduce_only

    try:
        if order_type == "MARKET":
            place_market_order(client, symbol, side, quantity, reduce_only=reduce_only)

        elif order_type == "LIMIT":
            tif = (args.time_in_force or "GTC").upper()
            place_limit_order(client, symbol, side, quantity, price, time_in_force=tif, reduce_only=reduce_only)

        elif order_type == "STOP_MARKET":
            place_stop_market_order(client, symbol, side, quantity, stop_price, reduce_only=reduce_only)

        return 0

    except BinanceAPIError as exc:
        print(f"\n🚫  Binance API error [{exc.code}]: {exc.message}\n", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"\n🚫  Unexpected error: {exc}\n", file=sys.stderr)
        logger.exception("Unhandled exception in cmd_place")
        return 3


def cmd_account(args: argparse.Namespace, client: BinanceFuturesClient, logger) -> int:
    """Print account balance summary."""
    try:
        account = client.get_account()
    except Exception as exc:
        print(f"\n🚫  Failed to fetch account info: {exc}\n", file=sys.stderr)
        logger.error("Account fetch error: %s", exc)
        return 1

    print("\n" + "═" * 52)
    print("  💼  ACCOUNT OVERVIEW")
    print("═" * 52)
    print(f"  {'Total Wallet Balance':<24} {account.get('totalWalletBalance')} USDT")
    print(f"  {'Available Balance':<24} {account.get('availableBalance')} USDT")
    print(f"  {'Total Unrealized PnL':<24} {account.get('totalUnrealizedProfit')} USDT")
    print(f"  {'Total Cross Margin':<24} {account.get('totalCrossWalletBalance')} USDT")
    print(f"  {'Can Trade':<24} {account.get('canTrade')}")
    print("═" * 52 + "\n")

    # Show non-zero asset balances
    assets = [a for a in account.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    if assets:
        print("  Asset Balances:")
        for a in assets:
            print(f"    {a['asset']:<10} {a['walletBalance']}")
        print()

    return 0


def cmd_open_orders(args: argparse.Namespace, client: BinanceFuturesClient, logger) -> int:
    """Print all open orders (optionally filtered by symbol)."""
    try:
        orders = client.get_open_orders(symbol=args.symbol if hasattr(args, "symbol") else None)
    except Exception as exc:
        print(f"\n🚫  Failed to fetch open orders: {exc}\n", file=sys.stderr)
        logger.error("Open orders fetch error: %s", exc)
        return 1

    if not orders:
        print("\n  ℹ️  No open orders found.\n")
        return 0

    print(f"\n  📂  OPEN ORDERS ({len(orders)} found)")
    print("─" * 70)
    for o in orders:
        print(
            f"  [{o.get('orderId')}]  {o.get('symbol'):<12} {o.get('side'):<5} "
            f"{o.get('type'):<14} qty={o.get('origQty')}  price={o.get('price')}  "
            f"status={o.get('status')}"
        )
    print("─" * 70 + "\n")
    return 0


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Binance Futures Testnet Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
  python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3200
  python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 85000 --reduce-only
  python cli.py account
  python cli.py open-orders --symbol BTCUSDT
        """,
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console log verbosity (default: INFO). File always captures DEBUG.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # ── place ──────────────────────────────────────────────────────────────
    place_parser = subparsers.add_parser("place", help="Place a new order")
    place_parser.add_argument("--symbol",   required=True, help="Trading pair, e.g. BTCUSDT")
    place_parser.add_argument("--side",     required=True, choices=["BUY", "SELL"], help="Order side")
    place_parser.add_argument(
        "--type", required=True,
        choices=["MARKET", "LIMIT", "STOP_MARKET"],
        dest="type",
        help="Order type",
    )
    place_parser.add_argument("--quantity",   required=True, type=float, help="Order quantity (base asset)")
    place_parser.add_argument("--price",      type=float, default=None, help="Limit price (required for LIMIT)")
    place_parser.add_argument("--stop-price", type=float, default=None, dest="stop_price",
                              help="Stop trigger price (required for STOP_MARKET)")
    place_parser.add_argument("--time-in-force", default="GTC", dest="time_in_force",
                              choices=["GTC", "IOC", "FOK"],
                              help="Time-in-force for LIMIT orders (default: GTC)")
    place_parser.add_argument("--reduce-only", action="store_true", dest="reduce_only",
                              help="Mark order as reduce-only (useful for stop-loss orders)")

    # ── account ────────────────────────────────────────────────────────────
    subparsers.add_parser("account", help="Show account balance summary")

    # ── open-orders ────────────────────────────────────────────────────────
    oo_parser = subparsers.add_parser("open-orders", help="List open orders")
    oo_parser.add_argument("--symbol", default=None, help="Filter by symbol (optional)")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    logger = setup_logging(log_level=args.log_level)
    logger.info("Trading bot started | command=%s", args.command)

    try:
        client = BinanceFuturesClient()
    except ValueError as exc:
        print(f"\n🚫  Configuration error: {exc}\n", file=sys.stderr)
        sys.exit(1)

    dispatch = {
        "place":       cmd_place,
        "account":     cmd_account,
        "open-orders": cmd_open_orders,
    }

    handler = dispatch.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)

    exit_code = handler(args, client, logger)
    logger.info("Command '%s' completed with exit code %d", args.command, exit_code)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
