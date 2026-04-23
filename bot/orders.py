"""
Order placement logic for Binance Futures Testnet.

Wraps the raw client methods with:
- Parameter construction per order type
- Clean response parsing
- Structured console output
"""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.logging_config import get_logger

logger = get_logger("orders")


def _format_order_response(response: dict) -> dict:
    """
    Extract and normalise the key fields from a Binance order response.

    Returns a flat dict with human-friendly keys.
    """
    avg_price = response.get("avgPrice", "N/A")
    if avg_price and avg_price != "N/A":
        try:
            avg_price = f"{float(avg_price):.6f}".rstrip("0").rstrip(".")
        except (ValueError, TypeError):
            pass

    return {
        "order_id":      response.get("orderId"),
        "client_order_id": response.get("clientOrderId"),
        "symbol":        response.get("symbol"),
        "side":          response.get("side"),
        "type":          response.get("type"),
        "status":        response.get("status"),
        "price":         response.get("price", "N/A"),
        "stop_price":    response.get("stopPrice", "N/A"),
        "orig_qty":      response.get("origQty"),
        "executed_qty":  response.get("executedQty", "0"),
        "avg_price":     avg_price,
        "time_in_force": response.get("timeInForce", "N/A"),
        "reduce_only":   response.get("reduceOnly", False),
        "update_time":   response.get("updateTime"),
    }


def _print_order_summary(label: str, params: dict) -> None:
    """Print a bordered summary of the order request."""
    print("\n" + "─" * 52)
    print(f"  📋  {label}")
    print("─" * 52)
    for k, v in params.items():
        if v is not None:
            print(f"  {k:<20} {v}")
    print("─" * 52)


def _print_order_result(result: dict, success: bool) -> None:
    """Print the API response in a human-readable block."""
    icon = "✅" if success else "❌"
    status_line = "SUCCESS" if success else "FAILED"

    print("\n" + "═" * 52)
    print(f"  {icon}  ORDER {status_line}")
    print("═" * 52)
    for k, v in result.items():
        if v not in (None, "N/A", ""):
            label = k.replace("_", " ").title()
            print(f"  {label:<20} {v}")
    print("═" * 52 + "\n")



def place_market_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    quantity: Decimal,
    reduce_only: bool = False,
) -> dict:
    """
    Place a MARKET order on Binance Futures.

    Args:
        client:      Authenticated BinanceFuturesClient instance.
        symbol:      Trading pair, e.g. BTCUSDT.
        side:        'BUY' or 'SELL'.
        quantity:    Order quantity in base asset units.
        reduce_only: If True, order may only reduce an existing position.

    Returns:
        Parsed order response dict.
    """
    req_summary = {
        "Symbol":     symbol,
        "Side":       side,
        "Type":       "MARKET",
        "Quantity":   str(quantity),
        "Reduce Only": reduce_only,
    }
    _print_order_summary("MARKET ORDER REQUEST", req_summary)
    logger.info("Placing MARKET order | %s", req_summary)

    try:
        raw = client.place_order(
            symbol=symbol,
            side=side,
            type="MARKET",
            quantity=str(quantity),
            reduceOnly="true" if reduce_only else "false",
        )
    except BinanceAPIError as exc:
        logger.error("MARKET order failed | %s", exc)
        _print_order_result({"Error Code": exc.code, "Message": exc.message}, success=False)
        raise
    except Exception as exc:
        logger.error("Unexpected error placing MARKET order | %s", exc)
        _print_order_result({"Error": str(exc)}, success=False)
        raise

    result = _format_order_response(raw)
    _print_order_result(result, success=True)
    logger.info("MARKET order response | %s", result)
    return result


def place_limit_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    quantity: Decimal,
    price: Decimal,
    time_in_force: str = "GTC",
    reduce_only: bool = False,
) -> dict:
    """
    Place a LIMIT order on Binance Futures.

    Args:
        client:        Authenticated BinanceFuturesClient instance.
        symbol:        Trading pair, e.g. BTCUSDT.
        side:          'BUY' or 'SELL'.
        quantity:      Order quantity in base asset units.
        price:         Limit price.
        time_in_force: GTC (default), IOC, or FOK.
        reduce_only:   If True, order may only reduce an existing position.

    Returns:
        Parsed order response dict.
    """
    req_summary = {
        "Symbol":        symbol,
        "Side":          side,
        "Type":          "LIMIT",
        "Quantity":      str(quantity),
        "Price":         str(price),
        "Time In Force": time_in_force,
        "Reduce Only":   reduce_only,
    }
    _print_order_summary("LIMIT ORDER REQUEST", req_summary)
    logger.info("Placing LIMIT order | %s", req_summary)

    try:
        raw = client.place_order(
            symbol=symbol,
            side=side,
            type="LIMIT",
            quantity=str(quantity),
            price=str(price),
            timeInForce=time_in_force,
            reduceOnly="true" if reduce_only else "false",
        )
    except BinanceAPIError as exc:
        logger.error("LIMIT order failed | %s", exc)
        _print_order_result({"Error Code": exc.code, "Message": exc.message}, success=False)
        raise
    except Exception as exc:
        logger.error("Unexpected error placing LIMIT order | %s", exc)
        _print_order_result({"Error": str(exc)}, success=False)
        raise

    result = _format_order_response(raw)
    _print_order_result(result, success=True)
    logger.info("LIMIT order response | %s", result)
    return result


def place_stop_market_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    quantity: Decimal,
    stop_price: Decimal,
    reduce_only: bool = False,
) -> dict:
    """
    Place a STOP_MARKET order on Binance Futures (bonus order type).

    Executes at market price once the stop_price is triggered.

    Args:
        client:      Authenticated BinanceFuturesClient instance.
        symbol:      Trading pair, e.g. BTCUSDT.
        side:        'BUY' or 'SELL'.
        quantity:    Order quantity in base asset units.
        stop_price:  Price that triggers the market order.
        reduce_only: Typically True for stop-loss orders.

    Returns:
        Parsed order response dict.
    """
    req_summary = {
        "Symbol":      symbol,
        "Side":        side,
        "Type":        "STOP_MARKET",
        "Quantity":    str(quantity),
        "Stop Price":  str(stop_price),
        "Reduce Only": reduce_only,
    }
    _print_order_summary("STOP_MARKET ORDER REQUEST", req_summary)
    logger.info("Placing STOP_MARKET order | %s", req_summary)

    try:
        raw = client.place_order(
            symbol=symbol,
            side=side,
            type="STOP_MARKET",
            quantity=str(quantity),
            stopPrice=str(stop_price),
            reduceOnly="true" if reduce_only else "false",
        )
    except BinanceAPIError as exc:
        logger.error("STOP_MARKET order failed | %s", exc)
        _print_order_result({"Error Code": exc.code, "Message": exc.message}, success=False)
        raise
    except Exception as exc:
        logger.error("Unexpected error placing STOP_MARKET order | %s", exc)
        _print_order_result({"Error": str(exc)}, success=False)
        raise

    result = _format_order_response(raw)
    _print_order_result(result, success=True)
    logger.info("STOP_MARKET order response | %s", result)
    return result
