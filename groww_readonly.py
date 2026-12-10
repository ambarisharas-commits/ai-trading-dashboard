"""Read-only Groww API helpers for the NIFTY/BANK NIFTY Streamlit dashboard.

This module intentionally contains no order-placement functions.
Credentials must be stored in Streamlit secrets, never in source code.
"""
from __future__ import annotations

from datetime import date
from typing import Any


def create_groww_client(api_key: str, api_secret: str):
    """Authenticate with Groww's API-key/secret flow and return a client.

    Groww documents that this flow requires daily approval on its Cloud API Keys page.
    """
    if not api_key or not api_secret:
        raise ValueError("Add GROWW_API_KEY and GROWW_API_SECRET to Streamlit secrets.")
    try:
        from growwapi import GrowwAPI
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Add 'growwapi' to requirements.txt.") from exc

    token = GrowwAPI.get_access_token(api_key=api_key, secret=api_secret)
    return GrowwAPI(token)


def get_index_quotes(client) -> dict[str, Any]:
    """Fetch current NIFTY and BANKNIFTY index quotes (NSE cash segment)."""
    results = {}
    for label, symbol in (("NIFTY", "NIFTY"), ("BANK NIFTY", "BANKNIFTY")):
        results[label] = client.get_quote(
            exchange=client.EXCHANGE_NSE,
            segment=client.SEGMENT_CASH,
            trading_symbol=symbol,
        )
    return results


def get_option_chain(client, underlying: str, expiry_date: date | str) -> dict[str, Any]:
    """Fetch one expiry's option chain for NIFTY or BANKNIFTY."""
    if underlying not in {"NIFTY", "BANKNIFTY"}:
        raise ValueError("Underlying must be NIFTY or BANKNIFTY.")
    expiry_text = expiry_date.isoformat() if isinstance(expiry_date, date) else str(expiry_date)
    return client.get_option_chain(
        exchange=client.EXCHANGE_NSE,
        underlying=underlying,
        expiry_date=expiry_text,
    )


def get_option_expiries(client, underlying: str) -> list[str]:
    """Fetch available expiry dates for NIFTY or BANKNIFTY."""
    if underlying not in {"NIFTY", "BANKNIFTY"}:
        raise ValueError("Underlying must be NIFTY or BANKNIFTY.")
    response = client.get_expiries(
        exchange=client.EXCHANGE_NSE,
        underlying_symbol=underlying,
    )
    if isinstance(response, dict):
        return response.get("expiries", [])
    return response

    """Fetch available expiry dates. Requires a current Groww SDK exposing get_expiries."""
    if underlying not in {"NIFTY", "BANKNIFTY"}:
        raise ValueError("Underlying must be NIFTY or BANKNIFTY.")
    if not hasattr(client, "get_expiries"):
        raise RuntimeError("This installed Groww SDK does not expose get_expiries; update growwapi.")
    return client.get_expiries(exchange=client.EXCHANGE_NSE, underlying=underlying)
