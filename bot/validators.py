"""
Input validation for CLI arguments passed to the trading bot.
All validators raise ValueError with descriptive messages on failure.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

from bot.logging_config import get_logger

logger = get_logger("validators")

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}


def validate_symbol(symbol: str) -> str:
    """
    Normalise and validate a trading symbol.

    Rules:
    - Must be a non-empty string.
    - Converted to uppercase.
    - Must end with a known quote asset (USDT, BUSD, BTC, ETH, BNB).
    """
    if not symbol or not symbol.strip():
        raise ValueError("Symbol cannot be empty.")

    symbol = symbol.strip().upper()

    known_quotes = ("USDT", "BUSD", "BTC", "ETH", "BNB")
    if not any(symbol.endswith(q) for q in known_quotes):
        raise ValueError(
            f"Symbol '{symbol}' does not end with a recognised quote asset "
            f"({', '.join(known_quotes)}). Example: BTCUSDT"
        )

    if len(symbol) < 5:
        raise ValueError(f"Symbol '{symbol}' is too short to be valid.")

    logger.debug("Symbol validated: %s", symbol)
    return symbol


def validate_side(side: str) -> str:
    """Validate order side (BUY or SELL)."""
    if not side:
        raise ValueError("Side cannot be empty.")

    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValueError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )

    logger.debug("Side validated: %s", side)
    return side


def validate_order_type(order_type: str) -> str:
    """Validate order type (MARKET, LIMIT, STOP_MARKET)."""
    if not order_type:
        raise ValueError("Order type cannot be empty.")

    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )

    logger.debug("Order type validated: %s", order_type)
    return order_type


def validate_quantity(quantity: str | float) -> Decimal:
    """
    Validate and parse order quantity.

    Must be a positive number with at most 8 decimal places.
    """
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Invalid quantity '{quantity}'. Must be a numeric value.")

    if qty <= 0:
        raise ValueError(f"Quantity must be greater than zero, got '{quantity}'.")

    if qty.as_tuple().exponent < -8:
        raise ValueError("Quantity has more than 8 decimal places, which Binance does not support.")

    logger.debug("Quantity validated: %s", qty)
    return qty


def validate_price(price: Optional[str | float], order_type: str) -> Optional[Decimal]:
    """
    Validate and parse limit price.

    - Required when order_type is LIMIT or STOP_MARKET.
    - Ignored (returns None) for MARKET orders.
    """
    if order_type in ("LIMIT", "STOP_MARKET"):
        if price is None:
            raise ValueError(f"Price is required for {order_type} orders.")

        try:
            p = Decimal(str(price))
        except InvalidOperation:
            raise ValueError(f"Invalid price '{price}'. Must be a numeric value.")

        if p <= 0:
            raise ValueError(f"Price must be greater than zero, got '{price}'.")

        logger.debug("Price validated: %s", p)
        return p

    # MARKET order — price is irrelevant
    if price is not None:
        logger.warning(
            "Price '%s' supplied for a MARKET order — it will be ignored.", price
        )

    return None


def validate_stop_price(stop_price: Optional[str | float], order_type: str) -> Optional[Decimal]:
    """Validate stop price — required only for STOP_MARKET orders."""
    if order_type == "STOP_MARKET":
        if stop_price is None:
            raise ValueError("Stop price (--stop-price) is required for STOP_MARKET orders.")

        try:
            sp = Decimal(str(stop_price))
        except InvalidOperation:
            raise ValueError(f"Invalid stop price '{stop_price}'. Must be a numeric value.")

        if sp <= 0:
            raise ValueError(f"Stop price must be greater than zero, got '{stop_price}'.")

        logger.debug("Stop price validated: %s", sp)
        return sp

    return None


def validate_all(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: Optional[str | float] = None,
    stop_price: Optional[str | float] = None,
) -> dict:
    """
    Run all validators and return a clean params dict.

    Raises ValueError with a combined message if any field is invalid.
    """
    errors = []

    results = {}

    for field, fn, args in [
        ("symbol",     validate_symbol,     (symbol,)),
        ("side",       validate_side,       (side,)),
        ("order_type", validate_order_type, (order_type,)),
        ("quantity",   validate_quantity,   (quantity,)),
    ]:
        try:
            results[field] = fn(*args)
        except ValueError as exc:
            errors.append(str(exc))

    # Price and stop price depend on validated order_type
    ot = results.get("order_type", order_type.strip().upper() if order_type else "")
    try:
        results["price"] = validate_price(price, ot)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        results["stop_price"] = validate_stop_price(stop_price, ot)
    except ValueError as exc:
        errors.append(str(exc))

    if errors:
        raise ValueError("Validation failed:\n  • " + "\n  • ".join(errors))

    return results
