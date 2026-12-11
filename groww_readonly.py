"""Read-only Groww API helpers for the NIFTY / BANK NIFTY dashboard.

Market-data calls only: no order placement, modification, cancellation, or
position-management functions. Store credentials in Streamlit Secrets.
"""

from __future__ import annotations

from datetime import date
from typing import Any


def create_groww_client(api_key: str, api_secret: str):
    """Create an authenticated Groww client using API key + secret."""
    if not api_key or not api_secret:
        raise ValueError(
            "Add GROWW_API_KEY and GROWW_API_SECRET to Streamlit Secrets."
        )

    try:
        from growwapi import GrowwAPI
    except ImportError as exc:
        raise RuntimeError(
            "Add 'growwapi' to requirements.txt."
        ) from exc

    access_token = GrowwAPI.get_access_token(
        api_key=api_key,
        secret=api_secret
    )

    return GrowwAPI(access_token)


def get_option_expiries(client, underlying: str) -> list[str]:
    """Return expiry dates using Groww's documented get_expiries parameters."""

    if underlying not in {"NIFTY", "BANKNIFTY"}:
        raise ValueError("Underlying must be NIFTY or BANKNIFTY.")

    today = date.today()

    years = (
        [today.year, today.year + 1]
        if today.month >= 11
        else [today.year]
    )

    found: list[str] = []

    for year in years:
        response = client.get_expiries(
            exchange=client.EXCHANGE_NSE,
            underlying_symbol=underlying,
            year=year,
        )

        if isinstance(response, dict):
            dates = response.get("expiries")

            if dates is None:
                payload = response.get("payload", {})
                dates = (
                    payload.get("expiries", [])
                    if isinstance(payload, dict)
                    else []
                )
        else:
            dates = response or []

        found.extend(str(item) for item in dates)

    return sorted({
        item for item in found
        if item >= today.isoformat()
    })


def get_option_chain(
    client,
    underlying: str,
    expiry_date: date | str
) -> dict[str, Any]:
    """Fetch a read-only option-chain snapshot including Greeks, LTP, OI and volume."""

    if underlying not in {"NIFTY", "BANKNIFTY"}:
        raise ValueError("Underlying must be NIFTY or BANKNIFTY.")

    expiry_text = (
        expiry_date.isoformat()
        if isinstance(expiry_date, date)
        else str(expiry_date)
    )

    response = client.get_option_chain(
        exchange=client.EXCHANGE_NSE,
        underlying=underlying,
        expiry_date=expiry_text,
    )

    if not isinstance(response, dict):
        raise RuntimeError(
            "Groww returned an unexpected option-chain response."
        )

    return response


def get_index_quote(client, trading_symbol: str) -> dict[str, Any]:
    """Fetch a read-only NSE cash quote for NIFTY or BANKNIFTY."""

    if trading_symbol not in {"NIFTY", "BANKNIFTY"}:
        raise ValueError(
            "Trading symbol must be NIFTY or BANKNIFTY."
        )

    return client.get_quote(
        exchange=client.EXCHANGE_NSE,
        segment=client.SEGMENT_CASH,
        trading_symbol=trading_symbol,
    )
