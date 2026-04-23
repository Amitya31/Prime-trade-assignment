"""
Binance Futures Testnet REST client.

Handles:
- HMAC-SHA256 request signing
- Timestamping
- HTTP session management
- Structured request/response logging
- API & network error handling
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Any, Optional
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from bot.logging_config import get_logger

logger = get_logger("client")

BASE_URL = "https://testnet.binancefuture.com"
API_VERSION = "/fapi/v1"
RECV_WINDOW = 5000  # milliseconds


class BinanceAPIError(Exception):
    """Raised when the Binance API returns a non-2xx response or error payload."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"Binance API Error {code}: {message}")


class BinanceFuturesClient:
    """
    Thin wrapper around the Binance USDT-M Futures REST API.

    Attributes:
        api_key:    Loaded from BINANCE_API_KEY env var or passed directly.
        api_secret: Loaded from BINANCE_API_SECRET env var or passed directly.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        base_url: str = BASE_URL,
        timeout: int = 10,
    ) -> None:
        self.api_key = api_key or os.environ.get("BINANCE_API_KEY", "")
        self.api_secret = api_secret or os.environ.get("BINANCE_API_SECRET", "")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        if not self.api_key or not self.api_secret:
            raise ValueError(
                "API key and secret are required. "
                "Set BINANCE_API_KEY and BINANCE_API_SECRET environment variables."
            )

        self._session = self._build_session()
        logger.info("BinanceFuturesClient initialised (base_url=%s)", self.base_url)

    # ------------------------------------------------------------------
    # Session helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_session() -> requests.Session:
        """Return a requests.Session with retry logic and keep-alive."""
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "DELETE"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        return session


    def _sign(self, params: dict) -> dict:
        """Add timestamp and HMAC-SHA256 signature to a params dict."""
        params["timestamp"] = int(time.time() * 1000)
        params["recvWindow"] = RECV_WINDOW
        query_string = urlencode(params)
        signature = hmac.new(
            self.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        params["signature"] = signature
        return params

    def _headers(self) -> dict:
        return {"X-MBX-APIKEY": self.api_key, "Content-Type": "application/json"}

    def _get(self, endpoint: str, params: Optional[dict] = None, signed: bool = False) -> Any:
        params = params or {}
        if signed:
            params = self._sign(params)
        url = f"{self.base_url}{API_VERSION}{endpoint}"
        logger.debug("GET %s params=%s", url, {k: v for k, v in params.items() if k != "signature"})

        try:
            resp = self._session.get(url, params=params, headers=self._headers(), timeout=self.timeout)
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network connection error: %s", exc)
            raise
        except requests.exceptions.Timeout:
            logger.error("Request timed out after %ds", self.timeout)
            raise

        return self._handle_response(resp)

    def _post(self, endpoint: str, params: Optional[dict] = None) -> Any:
        params = params or {}
        params = self._sign(params)
        url = f"{self.base_url}{API_VERSION}{endpoint}"

        # Log request (omit signature for security)
        safe_params = {k: v for k, v in params.items() if k != "signature"}
        logger.info("POST %s | request_params=%s", url, safe_params)

        try:
            resp = self._session.post(
                url, params=params, headers=self._headers(), timeout=self.timeout
            )
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network connection error on POST %s: %s", endpoint, exc)
            raise
        except requests.exceptions.Timeout:
            logger.error("POST %s timed out after %ds", endpoint, self.timeout)
            raise

        return self._handle_response(resp)

    @staticmethod
    def _handle_response(resp: requests.Response) -> Any:
        """Parse response JSON and raise BinanceAPIError on failure."""
        logger.debug(
            "Response HTTP %d | url=%s | body=%s",
            resp.status_code,
            resp.url,
            resp.text[:2000],
        )

        try:
            data = resp.json()
        except ValueError:
            logger.error("Non-JSON response (HTTP %d): %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()

        if isinstance(data, dict) and "code" in data and data["code"] != 200 and data["code"] < 0:
            logger.error("Binance API error response: %s", data)
            raise BinanceAPIError(code=data["code"], message=data.get("msg", "Unknown error"))

        if not resp.ok:
            logger.error("HTTP error %d: %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()

        logger.info("Response OK (HTTP %d)", resp.status_code)
        return data


    def get_server_time(self) -> int:
        """Return the Binance server time in milliseconds."""
        data = self._get("/time")
        return data["serverTime"]

    def get_exchange_info(self) -> dict:
        """Return exchange info (symbol filters, trading rules, etc.)."""
        return self._get("/exchangeInfo")

    def get_account(self) -> dict:
        """Return current account information (balances, positions)."""
        return self._get("/account", signed=True)

    def get_position_risk(self, symbol: Optional[str] = None) -> list:
        """Return current position risk for all or a specific symbol."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._get("/positionRisk", params=params, signed=True)

    def place_order(self, **kwargs) -> dict:
        """
        Place a new order on Binance Futures.

        Accepted kwargs map directly to Binance API params:
            symbol, side, type, quantity, price, stopPrice, timeInForce, reduceOnly, newClientOrderId
        """
        params = {k: str(v) for k, v in kwargs.items() if v is not None}
        logger.info("Placing order | params=%s", params)
        result = self._post("/order", params=params)
        logger.info("Order placed successfully | orderId=%s | status=%s", result.get("orderId"), result.get("status"))
        return result

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        """Cancel an open order by symbol and order ID."""
        params = {"symbol": symbol, "orderId": order_id}
        params = self._sign(params)
        url = f"{self.base_url}{API_VERSION}/order"
        logger.info("Cancelling order | symbol=%s | orderId=%s", symbol, order_id)

        try:
            resp = self._session.delete(url, params=params, headers=self._headers(), timeout=self.timeout)
        except requests.exceptions.RequestException as exc:
            logger.error("Cancel order failed: %s", exc)
            raise

        return self._handle_response(resp)

    def get_open_orders(self, symbol: Optional[str] = None) -> list:
        """Return all open orders, optionally filtered by symbol."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._get("/openOrders", params=params, signed=True)
