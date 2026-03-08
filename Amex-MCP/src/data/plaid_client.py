"""
Plaid Sandbox Integration + Mock Transaction Injection
Pulls real Plaid sandbox data, then sprinkles in curated Amex Gold
qualifying transactions (Grubhub, Uber Eats, Dunkin', Resy) that
Plaid sandbox doesn't naturally include.
"""

import os
import json
from datetime import datetime, date, timedelta
from typing import Optional
import httpx

# ─── Plaid API Config ─────────────────────────────────────────────────────────

PLAID_BASE_URLS = {
    "sandbox": "https://sandbox.plaid.com",
    "development": "https://development.plaid.com",
    "production": "https://production.plaid.com",
}


def _get_plaid_headers() -> dict:
    return {
        "Content-Type": "application/json",
        "PLAID-CLIENT-ID": os.getenv("PLAID_CLIENT_ID", ""),
        "PLAID-SECRET": os.getenv("PLAID_SECRET", ""),
    }


def _get_base_url() -> str:
    env = os.getenv("PLAID_ENV", "sandbox")
    return PLAID_BASE_URLS.get(env, PLAID_BASE_URLS["sandbox"])


# ─── Mock Transactions (injected to supplement Plaid sandbox data) ────────────
# These represent the Amex Gold qualifying merchants that Plaid sandbox
# doesn't naturally include. Amounts are realistic for NYC.

def _get_mock_transactions(year: int, month: int) -> list:
    """
    Generate curated mock transactions for the given month.
    Sprinkled in naturally alongside real Plaid data.
    """
    # Build dates within the requested month
    def d(day: int) -> str:
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return date(year, month, 1).isoformat()

    mock_txns = [
        # ── Dunkin' (Gold credit: $7/month) ──────────────────────────────────
        {
            "transaction_id": f"mock_dunkin_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(3),
            "name": "Dunkin'",
            "merchant_name": "Dunkin'",
            "amount": 6.47,
            "category": ["Food and Drink", "Restaurants", "Coffee Shop"],
            "category_id": "13005043",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "dunkin_credit",
        },
        {
            "transaction_id": f"mock_dunkin_2_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(17),
            "name": "Dunkin'",
            "merchant_name": "Dunkin'",
            "amount": 5.23,
            "category": ["Food and Drink", "Restaurants", "Coffee Shop"],
            "category_id": "13005043",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "dunkin_credit",
        },

        # ── Grubhub (Gold dining credit: $10/month) ───────────────────────────
        {
            "transaction_id": f"mock_grubhub_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(7),
            "name": "Grubhub",
            "merchant_name": "Grubhub",
            "amount": 34.82,
            "category": ["Food and Drink", "Restaurants"],
            "category_id": "13005000",
            "payment_channel": "online",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "dining_credit",
        },
        {
            "transaction_id": f"mock_grubhub_2_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(21),
            "name": "Grubhub",
            "merchant_name": "Grubhub",
            "amount": 28.15,
            "category": ["Food and Drink", "Restaurants"],
            "category_id": "13005000",
            "payment_channel": "online",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "dining_credit",
        },

        # ── Uber Eats (Gold Uber Cash: $10/month) ─────────────────────────────
        {
            "transaction_id": f"mock_ubereats_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(5),
            "name": "Uber Eats",
            "merchant_name": "Uber Eats",
            "amount": 42.30,
            "category": ["Food and Drink", "Restaurants"],
            "category_id": "13005000",
            "payment_channel": "online",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "uber_cash",
        },
        {
            "transaction_id": f"mock_uber_ride_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(12),
            "name": "Uber",
            "merchant_name": "Uber",
            "amount": 18.75,
            "category": ["Travel", "Taxi"],
            "category_id": "22016000",
            "payment_channel": "online",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "uber_cash",
        },

        # ── Resy restaurant (Gold Resy credit: $50 semi-annual) ───────────────
        # Resy credit can't be auto-detected from merchant name alone,
        # but we flag these as potential Resy bookings for cross-reference
        {
            "transaction_id": f"mock_resy_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(14),
            "name": "Carbone NYC",
            "merchant_name": "Carbone",
            "amount": 187.50,
            "category": ["Food and Drink", "Restaurants"],
            "category_id": "13005000",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": "resy_credit",
            "_resy_eligible": True,
            "_resy_note": "Carbone is a Resy partner restaurant",
        },

        # ── Additional dining (4x MR points) ─────────────────────────────────
        {
            "transaction_id": f"mock_dining_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(9),
            "name": "Via Carota",
            "merchant_name": "Via Carota",
            "amount": 124.00,
            "category": ["Food and Drink", "Restaurants"],
            "category_id": "13005000",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": None,
        },
        {
            "transaction_id": f"mock_dining_2_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(22),
            "name": "Don Angie",
            "merchant_name": "Don Angie",
            "amount": 156.40,
            "category": ["Food and Drink", "Restaurants"],
            "category_id": "13005000",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": None,
        },

        # ── Supermarket (4x MR points) ────────────────────────────────────────
        {
            "transaction_id": f"mock_grocery_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(6),
            "name": "Whole Foods Market",
            "merchant_name": "Whole Foods Market",
            "amount": 89.34,
            "category": ["Shops", "Supermarkets and Groceries"],
            "category_id": "19047000",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": None,
        },
        {
            "transaction_id": f"mock_grocery_2_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(19),
            "name": "Trader Joe's",
            "merchant_name": "Trader Joe's",
            "amount": 67.21,
            "category": ["Shops", "Supermarkets and Groceries"],
            "category_id": "19047000",
            "payment_channel": "in store",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": None,
        },

        # ── Flight (3x MR points) ─────────────────────────────────────────────
        {
            "transaction_id": f"mock_flight_1_{year}_{month}",
            "account_id": "mock_checking",
            "date": d(2),
            "name": "DELTA AIR LINES",
            "merchant_name": "Delta Air Lines",
            "amount": 342.00,
            "category": ["Travel", "Airlines and Aviation Services"],
            "category_id": "22001000",
            "payment_channel": "online",
            "pending": False,
            "currency_code": "USD",
            "_mock": True,
            "_credit_type": None,
        },
    ]

    return mock_txns


# ─── Plaid API Calls ──────────────────────────────────────────────────────────

async def get_plaid_transactions(
    start_date: str,
    end_date: str,
    access_token: str = None,
) -> dict:
    """
    Fetch transactions from Plaid sandbox.
    Falls back to pure mock data if no access token is configured.
    Returns merged real + mock transactions.
    """
    access_token = access_token or os.getenv("PLAID_ACCESS_TOKEN", "")

    # Parse date range for mock generation
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    # Collect mock transactions for all months in range
    mock_txns = []
    current = date(start.year, start.month, 1)
    while current <= end:
        month_mocks = _get_mock_transactions(current.year, current.month)
        # Filter to date range
        month_mocks = [
            t for t in month_mocks
            if start_date <= t["date"] <= end_date
        ]
        mock_txns.extend(month_mocks)
        # Advance to next month
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)

    if not access_token:
        # No Plaid token — return mock-only data
        return {
            "transactions": sorted(mock_txns, key=lambda x: x["date"], reverse=True),
            "accounts": _get_mock_accounts(),
            "total_transactions": len(mock_txns),
            "data_source": "mock_only",
        }

    # Fetch from Plaid
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{_get_base_url()}/transactions/get",
                headers=_get_plaid_headers(),
                json={
                    "access_token": access_token,
                    "start_date": start_date,
                    "end_date": end_date,
                    "options": {
                        "count": 500,
                        "offset": 0,
                        "include_personal_finance_category": True,
                    },
                },
            )
            resp.raise_for_status()
            plaid_data = resp.json()

            real_txns = plaid_data.get("transactions", [])
            accounts = plaid_data.get("accounts", [])

            # Merge: real Plaid transactions + mock qualifying transactions
            # Deduplicate by transaction_id
            all_txns = real_txns + mock_txns
            seen = set()
            merged = []
            for t in all_txns:
                tid = t.get("transaction_id")
                if tid not in seen:
                    seen.add(tid)
                    merged.append(t)

            merged.sort(key=lambda x: x.get("date", ""), reverse=True)

            return {
                "transactions": merged,
                "accounts": accounts,
                "total_transactions": len(merged),
                "data_source": "plaid_sandbox_plus_mock",
            }

    except Exception as e:
        # Plaid call failed — fall back to mock data
        return {
            "transactions": sorted(mock_txns, key=lambda x: x["date"], reverse=True),
            "accounts": _get_mock_accounts(),
            "total_transactions": len(mock_txns),
            "data_source": "mock_fallback",
            "plaid_error": str(e),
        }


async def get_plaid_balance(access_token: str = None) -> dict:
    """Fetch account balances from Plaid."""
    access_token = access_token or os.getenv("PLAID_ACCESS_TOKEN", "")

    if not access_token:
        return {"accounts": _get_mock_accounts(), "data_source": "mock_only"}

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{_get_base_url()}/accounts/balance/get",
                headers=_get_plaid_headers(),
                json={"access_token": access_token},
            )
            resp.raise_for_status()
            data = resp.json()
            return {
                "accounts": data.get("accounts", []),
                "data_source": "plaid_sandbox",
            }
    except Exception as e:
        return {
            "accounts": _get_mock_accounts(),
            "data_source": "mock_fallback",
            "plaid_error": str(e),
        }


def _get_mock_accounts() -> list:
    """Mock account data for when Plaid is not connected."""
    return [
        {
            "account_id": "mock_checking",
            "name": "Gold Checking",
            "official_name": "Plaid Gold Standard 0% Interest Checking",
            "type": "depository",
            "subtype": "checking",
            "balances": {
                "available": 4823.50,
                "current": 4823.50,
                "limit": None,
                "iso_currency_code": "USD",
            },
            "mask": "0000",
        },
        {
            "account_id": "mock_savings",
            "name": "Gold Savings",
            "official_name": "Plaid Silver Standard 0.1% Interest Saving",
            "type": "depository",
            "subtype": "savings",
            "balances": {
                "available": 12450.00,
                "current": 12450.00,
                "limit": None,
                "iso_currency_code": "USD",
            },
            "mask": "1111",
        },
    ]


# ─── Transaction Categorization Helpers ──────────────────────────────────────

MERCHANT_CREDIT_MAP = {
    # Dunkin credit
    "dunkin": "dunkin_credit",
    "dunkin'": "dunkin_credit",
    "dunkin donuts": "dunkin_credit",
    # Dining credit
    "grubhub": "dining_credit",
    "the cheesecake factory": "dining_credit",
    "cheesecake factory": "dining_credit",
    "goldbelly": "dining_credit",
    "wine.com": "dining_credit",
    "five guys": "dining_credit",
    "milk bar": "dining_credit",
    # Uber cash
    "uber eats": "uber_cash",
    "ubereats": "uber_cash",
    "uber": "uber_cash",
}

CATEGORY_MULTIPLIER_MAP = {
    # 4x categories
    "Food and Drink": 4,
    "Restaurants": 4,
    "Supermarkets and Groceries": 4,
    # 3x categories
    "Airlines and Aviation Services": 3,
    "Travel": 3,
    # 1x everything else
    "default": 1,
}


def classify_transaction(txn: dict) -> dict:
    """
    Enrich a transaction with:
    - credit_type: which Gold credit it qualifies for (if any)
    - points_multiplier: Gold card multiplier for this spend
    - points_earned: estimated MR points
    - category_label: human-readable category
    """
    merchant = (txn.get("merchant_name") or txn.get("name") or "").lower()
    categories = txn.get("category") or []
    amount = abs(txn.get("amount", 0))

    # Determine credit type
    credit_type = txn.get("_credit_type")  # from mock data
    if not credit_type:
        for key, ctype in MERCHANT_CREDIT_MAP.items():
            if key in merchant:
                credit_type = ctype
                break

    # Determine points multiplier
    # Note: Uber rides are 1x (not dining), Uber Eats is 4x (dining/delivery)
    multiplier = 1
    category_label = "Other"
    # Uber rides are 1x (taxi/rideshare), Uber Eats is 4x (food delivery)
    is_uber_ride = ("uber" in merchant and "eats" not in merchant
                    and any(c in ("Taxi", "Ride", "Travel") for c in categories))

    # Also check personal_finance_category (newer Plaid field)
    pfc = txn.get("personal_finance_category", {}) or {}
    pfc_primary = (pfc.get("primary") or "").upper()
    pfc_detailed = (pfc.get("detailed") or "").upper()

    for cat in categories:
        if is_uber_ride:
            multiplier = 1
            category_label = "Travel"
            break
        elif "Restaurant" in cat or "Food and Drink" in cat or "Coffee" in cat:
            multiplier = 4
            category_label = "Dining"
            break
        elif "Supermarket" in cat or "Groceries" in cat or "Grocery" in cat:
            multiplier = 4
            category_label = "Groceries"
            break
        elif "Airline" in cat or "Aviation" in cat or "Airlines" in cat:
            multiplier = 3
            category_label = "Flights"
            break
        elif "Taxi" in cat or "Ride" in cat:
            multiplier = 1
            category_label = "Travel"
            break
        elif "Travel" in cat:
            multiplier = 3
            category_label = "Travel"
            break

    # Fallback: use personal_finance_category if categories didn't match
    if category_label == "Other" and pfc_primary:
        if "FOOD_AND_DRINK" in pfc_primary or "RESTAURANT" in pfc_detailed:
            multiplier = 4
            category_label = "Dining"
        elif "GROCERY" in pfc_primary or "GROCERY" in pfc_detailed:
            multiplier = 4
            category_label = "Groceries"
        elif "TRAVEL" in pfc_primary:
            if "AIRLINE" in pfc_detailed:
                multiplier = 3
                category_label = "Flights"
            elif "TAXI" in pfc_detailed or "RIDE" in pfc_detailed:
                multiplier = 1
                category_label = "Travel"
            else:
                multiplier = 3
                category_label = "Travel"

    # Fallback: merchant name heuristics for common Plaid sandbox merchants
    if category_label == "Other":
        dining_merchants = {"mcdonald", "starbucks", "kfc", "subway", "chipotle",
                           "domino", "pizza", "burger", "taco", "wendy", "chick-fil"}
        grocery_merchants = {"whole foods", "trader joe", "safeway", "kroger",
                            "wegmans", "publix", "costco", "target", "walmart"}
        airline_merchants = {"united airlines", "american airlines", "delta",
                            "southwest", "jetblue", "alaska airlines"}
        for dm in dining_merchants:
            if dm in merchant:
                multiplier = 4
                category_label = "Dining"
                break
        if category_label == "Other":
            for gm in grocery_merchants:
                if gm in merchant:
                    multiplier = 4
                    category_label = "Groceries"
                    break
        if category_label == "Other":
            for am in airline_merchants:
                if am in merchant:
                    multiplier = 3
                    category_label = "Flights"
                    break


    if category_label == "Other" and categories:
        category_label = categories[-1] if categories else "Other"

    points_earned = round(amount * multiplier)

    return {
        **txn,
        "credit_type": credit_type,
        "points_multiplier": multiplier,
        "points_earned": points_earned,
        "category_label": category_label,
        "amount_display": f"${amount:.2f}",
    }


def scrub_pii(txn: dict) -> dict:
    """Remove sensitive fields before returning to LLM."""
    safe_fields = {
        "transaction_id", "date", "name", "merchant_name", "amount",
        "category", "category_label", "payment_channel", "pending",
        "currency_code", "credit_type", "points_multiplier", "points_earned",
        "amount_display", "_mock", "_resy_eligible", "_resy_note",
    }
    return {k: v for k, v in txn.items() if k in safe_fields}
