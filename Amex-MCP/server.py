"""
Amex Gold MCP Server
Compatible with Claude Desktop via stdio transport.
All tools validated through middleware (API key + rate limiting).
"""

import os
import sys
import json
import asyncio
import subprocess
import webbrowser
from datetime import datetime, date, timedelta
from typing import Optional, Any

from dotenv import load_dotenv
load_dotenv()

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

from src.config.benefits import GOLD_CARD_BENEFITS
from src.config.redemptions import MR_REDEMPTION_OPTIONS, TRANSFER_PARTNERS, REDEMPTION_CATEGORIES
from src.data.state import (
    get_points_balance, set_points_balance as _set_points_balance,
    get_credit_override, set_credit_override,
    get_all_credit_overrides,
    get_redemption_goal, set_redemption_goal as _set_redemption_goal,
    get_credit_reminders, add_credit_reminder,
    create_commit_token, consume_commit_token,
)
from src.data.plaid_client import (
    get_plaid_transactions, get_plaid_balance,
    classify_transaction, scrub_pii,
)
from src.data.places_client import get_nearby_dining as _get_nearby_dining
from src.tools.middleware import (
    validate_request, build_audit_meta, auth_error, rate_limit_error,
    authenticate_session, session_auth_error, is_session_authenticated, get_session_info,
)

# ─── Server Init ──────────────────────────────────────────────────────────────
app = Server("amex-gold-mcp")

# Delete any stale OAuth signal file from a previous session on startup
_OAUTH_SIGNAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".oauth_session")
try:
    if os.path.exists(_OAUTH_SIGNAL_FILE):
        os.remove(_OAUTH_SIGNAL_FILE)
except Exception:
    pass

# ─── Helpers ──────────────────────────────────────────────────────────────────

def today() -> date:
    return date.today()

def month_start() -> str:
    t = today()
    return date(t.year, t.month, 1).isoformat()

def month_end() -> str:
    t = today()
    if t.month == 12:
        last = date(t.year + 1, 1, 1) - timedelta(days=1)
    else:
        last = date(t.year, t.month + 1, 1) - timedelta(days=1)
    return last.isoformat()

def data_start() -> str:
    """
    Smart start date for transaction queries.
    If we're in the first 3 days of the month, look back 30 days
    so we always have meaningful data (mock transactions are spread
    across the month, not just day 1).
    """
    t = today()
    if t.day <= 3:
        return (t - timedelta(days=30)).isoformat()
    return month_start()

def data_end() -> str:
    """
    Smart end date — always include the full current month so mock
    transactions dated later in the month are included.
    """
    return month_end()

def days_until_month_end() -> int:
    return (date.fromisoformat(month_end()) - today()).days + 1

def current_half() -> str:
    return "H1" if today().month <= 6 else "H2"

def half_end_date() -> str:
    t = today()
    if t.month <= 6:
        return date(t.year, 6, 30).isoformat()
    else:
        return date(t.year, 12, 31).isoformat()

def days_until_half_end() -> int:
    return (date.fromisoformat(half_end_date()) - today()).days + 1

def ok(result: dict) -> list[types.TextContent]:
    return [types.TextContent(type="text", text=json.dumps(result, indent=2, default=str))]

def err(message: str) -> list[types.TextContent]:
    return [types.TextContent(type="text", text=json.dumps({"error": True, "message": message}, indent=2))]

def raise_auth_error(msg: str):
    """Raise a hard MCP error for session auth failures — cannot be ignored by Claude."""
    raise ValueError(
        f"AUTHENTICATION_REQUIRED: {msg} | "
        "You MUST call connect_bank first. "
        "Complete the Plaid browser flow, then call connect_bank again to verify. "
        "Do NOT call any other tool until connect_bank returns status=authenticated."
    )


# ─── Tool Definitions ─────────────────────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_card_benefits",
            description="Full Amex Gold card benefits overview — points multipliers (4x dining, 4x groceries, 3x flights), annual credits ($120 dining, $120 Uber, $100 Resy, $84 Dunkin), and other perks. Call proactively when user asks about card value or membership.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="get_credit_utilization",
            description="Core tool. Returns utilization status for every monthly and semi-annual credit with amount used, amount remaining, percentage, days until reset, and qualifying transactions. Call proactively whenever dining, Uber, Dunkin, or Resy is mentioned.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="get_spending_summary",
            description="Category breakdown for current month and YTD. Points earned per category with Gold multiplier applied. Highlights where 4x is being maximized vs missed.",
            inputSchema={
                "type": "object",
                "properties": {
                    "period": {"type": "string", "enum": ["current_month", "ytd", "last_month"], "description": "Time period for summary. Defaults to current_month."},
                },
                "required": [],
            },
        ),
        types.Tool(
            name="get_recent_transactions",
            description="Sanitized transaction history — merchant name, amount, date, category, estimated points earned. Do NOT call proactively — explicit user request only.",
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Number of transactions to return (max 50, default 20)"},
                    "category": {"type": "string", "description": "Filter by category: dining, groceries, flights, travel, other"},
                },
                "required": [],
            },
        ),
        types.Tool(
            name="get_points_estimate",
            description="Calculates estimated MR points earned this month based on actual spend and Gold multipliers. Call when user asks how many points they are earning.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="get_nearby_dining",
            description="Calls Google Places API to surface upscale NYC restaurants relevant to user's dining intent. Flags which are bookable on Resy and where the $50 Resy credit or $10 dining credit applies. Call proactively when user mentions dinner, dining, or going out.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Dining intent or neighborhood, e.g. 'West Village tonight', 'Italian midtown', 'special occasion'"},
                    "max_results": {"type": "integer", "description": "Max restaurants to return (default 5)"},
                },
                "required": ["query"],
            },
        ),
        types.Tool(
            name="get_redemption_options",
            description=(
                "Returns published MR point redemption methods and their CPP (cents-per-point) values. "
                "STRICT DATA POLICY: List the redemption options and their CPP values. No opinions. No 'best', 'worst', 'avoid', 'good value', 'poor value'. "
                "If user asks how to redeem points: list all available methods with CPP. "
                "If user asks how to use points for a specific purchase (shoes, food, flights, hotels, etc.): "
                "identify the closest Amex redemption type that matches and state its CPP. Nothing more. "
                "American Express does not provide financial advice."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "intent": {"type": "string", "description": "Optional: travel destination or redemption goal, e.g. 'Tokyo', 'Europe business class', 'cash back'"},
                    "min_points": {"type": "integer", "description": "Optional: filter to options requiring at least this many points"},
                },
                "required": [],
            },
        ),
        types.Tool(
            name="get_rewards_balance",
            description="Returns the user's stored MR points balance. If no balance has been set, prompts user to set it via set_points_balance. Also shows progress toward any active redemption goal.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="analyze_membership_value",
            description="ASYNC tool. Deep analysis: annual fee vs total credits captured, are you on track to justify the $325 Gold card fee, specific recommendations by category. Returns job_id immediately, delivers full report when complete. Call when user asks if their Gold card is worth it.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="stream_spending_insights",
            description="STREAMING tool. Progressively streams category-by-category spending analysis. Dining first, then groceries, then travel, then other. Each chunk includes spend, Gold multiplier status, points earned, credit utilization note.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="log_credit_used",
            description="WRITE — Two-phase commit. Manually mark a credit as used or update utilization. Phase 1 returns preview + confirmation token. Confirm with the token to execute. Use when a transaction hasn't appeared yet.",
            inputSchema={
                "type": "object",
                "properties": {
                    "credit_type": {"type": "string", "enum": ["dining_credit", "uber_cash", "resy_credit", "dunkin_credit"], "description": "Which credit to update"},
                    "amount_used": {"type": "number", "description": "Dollar amount used so far this period"},
                    "note": {"type": "string", "description": "Optional note about this update"},
                    "confirm_token": {"type": "string", "description": "Confirmation token from Phase 1. Provide this to execute the write."},
                },
                "required": ["credit_type", "amount_used"],
            },
        ),
        types.Tool(
            name="set_points_balance",
            description="WRITE — Two-phase commit. Manually update MR points balance. Phase 1 returns preview + confirmation token. Confirm with the token to execute. Primary way to keep balance current.",
            inputSchema={
                "type": "object",
                "properties": {
                    "balance": {"type": "integer", "description": "Your current MR points balance"},
                    "confirm_token": {"type": "string", "description": "Confirmation token from Phase 1. Provide this to execute the write."},
                },
                "required": ["balance"],
            },
        ),
        types.Tool(
            name="set_redemption_goal",
            description="WRITE — Two-phase commit. Set a target redemption goal, e.g. 'ANA business class to Tokyo, need 88,000 points'. Once set, get_rewards_balance shows progress automatically.",
            inputSchema={
                "type": "object",
                "properties": {
                    "description": {"type": "string", "description": "Goal description, e.g. 'ANA business class to Tokyo'"},
                    "points_needed": {"type": "integer", "description": "Total points required for this redemption"},
                    "partner": {"type": "string", "description": "Transfer partner or redemption type, e.g. 'ana', 'air_canada_aeroplan'"},
                    "confirm_token": {"type": "string", "description": "Confirmation token from Phase 1. Provide this to execute the write."},
                },
                "required": ["description", "points_needed"],
            },
        ),
        types.Tool(
            name="enroll_credit_reminder",
            description="WRITE — Two-phase commit. Set a reminder threshold for a credit, e.g. 'alert me when Dunkin credit is under $3 with more than 10 days left in the month'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "credit_type": {"type": "string", "enum": ["dining_credit", "uber_cash", "resy_credit", "dunkin_credit"]},
                    "threshold_remaining": {"type": "number", "description": "Alert when credit remaining drops below this amount"},
                    "min_days_remaining": {"type": "integer", "description": "Only alert if at least this many days remain in the period"},
                    "confirm_token": {"type": "string", "description": "Confirmation token from Phase 1. Provide this to execute the write."},
                },
                "required": ["credit_type", "threshold_remaining"],
            },
        ),
        types.Tool(
            name="connect_bank",
            description=(
                "AUTHENTICATION TOOL — Call this in two situations: "
                "(1) At the start of every session to launch the Plaid OAuth browser flow and authenticate. "
                "(2) After the user says they completed the browser flow — call connect_bank again to verify the signal file and unlock all other tools. "
                "IMPORTANT: If any other tool returns SESSION_NOT_AUTHENTICATED, immediately call connect_bank — do not call any other tool first. "
                "If the user says 'I completed it', 'I'm done', 'I've connected', or similar — call connect_bank immediately to verify and authenticate."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
    ]


# ─── Tool Call Handler ────────────────────────────────────────────────────────

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    """Route all tool calls through middleware then to the appropriate handler."""

    # ── get_card_benefits ─────────────────────────────────────────────────────
    if name == "get_card_benefits":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        credits = GOLD_CARD_BENEFITS["credits"]
        result = {
            "card": GOLD_CARD_BENEFITS["card_name"],
            "annual_fee": f"${GOLD_CARD_BENEFITS['annual_fee']}",
            "points_multipliers": {
                "4x_dining": "Restaurants worldwide (sit-down, fast food, cafes, bars, delivery)",
                "4x_groceries": "U.S. supermarkets up to $25,000/year, then 1x",
                "3x_flights": "Booked directly with airlines or amextravel.com",
                "1x_everything_else": "All other purchases",
            },
            "annual_credits": {
                "dining_credit": {
                    "value": "$10/month ($120/year)",
                    "partners": credits["dining_credit"]["qualifying_merchants"],
                    "how": credits["dining_credit"]["how_to_use"],
                },
                "uber_cash": {
                    "value": "$10/month ($120/year)",
                    "how": credits["uber_cash"]["how_to_use"],
                    "note": credits["uber_cash"]["note"],
                },
                "resy_credit": {
                    "value": "$50 semi-annual ($100/year)",
                    "periods": "Jan–Jun and Jul–Dec",
                    "how": credits["resy_credit"]["how_to_use"],
                    "note": credits["resy_credit"]["note"],
                },
                "dunkin_credit": {
                    "value": "$7/month ($84/year)",
                    "how": credits["dunkin_credit"]["how_to_use"],
                },
            },
            "total_annual_credit_value": f"${GOLD_CARD_BENEFITS['total_annual_credit_value']}",
            "net_value_after_credits": f"${abs(GOLD_CARD_BENEFITS['net_annual_fee_after_credits'])} net positive (credits exceed fee)",
            "other_perks": GOLD_CARD_BENEFITS["other_benefits"],
            "welcome_offer": GOLD_CARD_BENEFITS["welcome_offer"]["description"],
            **build_audit_meta("get_card_benefits", "read", "standard", "static_config"),
        }
        return ok(result)

    # ── get_credit_utilization ────────────────────────────────────────────────
    elif name == "get_credit_utilization":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        txn_data = await get_plaid_transactions(data_start(), data_end())
        txns = [classify_transaction(t) for t in txn_data["transactions"]]

        # Tally spend per credit type from transactions
        credit_spend = {"dining_credit": 0.0, "uber_cash": 0.0, "dunkin_credit": 0.0, "resy_credit": 0.0}
        credit_txns = {"dining_credit": [], "uber_cash": [], "dunkin_credit": [], "resy_credit": []}
        for t in txns:
            ct = t.get("credit_type")
            if ct in credit_spend:
                credit_spend[ct] += abs(t.get("amount", 0))
                credit_txns[ct].append({
                    "date": t["date"],
                    "merchant": t.get("merchant_name") or t.get("name"),
                    "amount": f"${abs(t.get('amount', 0)):.2f}",
                })

        # Apply manual overrides
        overrides = get_all_credit_overrides()
        for ct, override in overrides.items():
            if ct in credit_spend:
                credit_spend[ct] = override["amount_used"]

        days_left_month = days_until_month_end()
        days_left_half = days_until_half_end()

        def credit_status(credit_type, limit, period_days_left, period_label):
            used = round(credit_spend.get(credit_type, 0.0), 2)
            remaining = round(max(0, limit - used), 2)
            pct = round((used / limit) * 100) if limit > 0 else 0
            override = overrides.get(credit_type)
            return {
                "used": f"${used:.2f}",
                "remaining": f"${remaining:.2f}",
                "limit": f"${limit:.2f}",
                "utilization_pct": pct,
                "progress_bar": ("█" * (pct // 10)) + ("░" * (10 - pct // 10)),
                "days_until_reset": period_days_left,
                "period": period_label,
                "status": "✅ Fully used" if remaining == 0 else ("⚠️ Partially used" if used > 0 else "❌ Unused — act now!"),
                "qualifying_transactions": credit_txns.get(credit_type, []),
                "manually_overridden": override is not None,
                "override_note": override.get("note") if override else None,
            }

        result = {
            "as_of": today().isoformat(),
            "period": f"{today().strftime('%B %Y')}",
            "credits": {
                "dining_credit": {
                    "name": "$10/month Dining Credit",
                    "partners": ["Grubhub", "Cheesecake Factory", "Goldbelly", "Wine.com", "Five Guys", "Milk Bar"],
                    **credit_status("dining_credit", 10.0, days_left_month, "monthly"),
                },
                "uber_cash": {
                    "name": "$10/month Uber Cash",
                    "partners": ["Uber Eats", "Uber"],
                    **credit_status("uber_cash", 10.0, days_left_month, "monthly"),
                },
                "dunkin_credit": {
                    "name": "$7/month Dunkin' Credit",
                    "partners": ["Dunkin'"],
                    **credit_status("dunkin_credit", 7.0, days_left_month, "monthly"),
                },
                "resy_credit": {
                    "name": f"$50 Resy Credit ({current_half()})",
                    "partners": ["Resy partner restaurants"],
                    "note": "Resy credit requires booking via Resy app. Cannot be auto-detected from transactions alone.",
                    **credit_status("resy_credit", 50.0, days_left_half, f"semi-annual ({current_half()} ends {half_end_date()})"),
                },
            },
            "data_source": txn_data["data_source"],
            **build_audit_meta("get_credit_utilization", "read", "enhanced", txn_data["data_source"]),
        }
        return ok(result)

    # ── get_spending_summary ──────────────────────────────────────────────────
    elif name == "get_spending_summary":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        period = arguments.get("period", "current_month")
        t = today()
        if period == "current_month":
            start, end = month_start(), t.isoformat()
            label = t.strftime("%B %Y")
        elif period == "last_month":
            if t.month == 1:
                lm = date(t.year - 1, 12, 1)
            else:
                lm = date(t.year, t.month - 1, 1)
            start = lm.isoformat()
            end = (date(t.year, t.month, 1) - timedelta(days=1)).isoformat()
            label = lm.strftime("%B %Y")
        else:  # ytd
            start = date(t.year, 1, 1).isoformat()
            end = t.isoformat()
            label = f"YTD {t.year}"

        txn_data = await get_plaid_transactions(start, end)
        txns = [classify_transaction(t) for t in txn_data["transactions"]]

        cats = {"Dining": {"spend": 0.0, "points": 0, "multiplier": 4, "txn_count": 0},
                "Groceries": {"spend": 0.0, "points": 0, "multiplier": 4, "txn_count": 0},
                "Flights": {"spend": 0.0, "points": 0, "multiplier": 3, "txn_count": 0},
                "Travel": {"spend": 0.0, "points": 0, "multiplier": 3, "txn_count": 0},
                "Other": {"spend": 0.0, "points": 0, "multiplier": 1, "txn_count": 0}}

        for txn in txns:
            cat = txn.get("category_label", "Other")
            if cat not in cats:
                cat = "Other"
            amt = abs(txn.get("amount", 0))
            cats[cat]["spend"] += amt
            cats[cat]["points"] += txn.get("points_earned", 0)
            cats[cat]["txn_count"] += 1

        total_spend = sum(c["spend"] for c in cats.values())
        total_points = sum(c["points"] for c in cats.values())

        summary = {}
        for cat, data in cats.items():
            if data["spend"] > 0:
                summary[cat] = {
                    "spend": f"${data['spend']:.2f}",
                    "points_earned": data["points"],
                    "multiplier": f"{data['multiplier']}x",
                    "transaction_count": data["txn_count"],
                    "pct_of_total": f"{round(data['spend']/total_spend*100) if total_spend else 0}%",
                    "maximizing_4x": data["multiplier"] == 4,
                }

        result = {
            "period": label,
            "total_spend": f"${total_spend:.2f}",
            "total_points_earned": total_points,
            "category_breakdown": summary,
            "insight": f"You earned {total_points:,} MR points on ${total_spend:.2f} in spend this period.",
            "4x_categories_active": any(c["multiplier"] == 4 and c["spend"] > 0 for c in cats.values()),
            "data_source": txn_data["data_source"],
            **build_audit_meta("get_spending_summary", "read", "standard", txn_data["data_source"]),
        }
        return ok(result)

    # ── get_recent_transactions ───────────────────────────────────────────────
    elif name == "get_recent_transactions":
        allowed, msg = validate_request("sensitive_read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        limit = min(int(arguments.get("limit", 20)), 50)
        cat_filter = (arguments.get("category") or "").lower()

        txn_data = await get_plaid_transactions(data_start(), data_end())
        txns = [classify_transaction(t) for t in txn_data["transactions"]]

        if cat_filter:
            cat_map = {"dining": "Dining", "groceries": "Groceries", "flights": "Flights", "travel": "Travel", "other": "Other"}
            target = cat_map.get(cat_filter)
            if target:
                txns = [t for t in txns if t.get("category_label") == target]

        txns = txns[:limit]
        safe_txns = [scrub_pii(classify_transaction(t)) for t in txns]

        result = {
            "transactions": safe_txns,
            "count": len(safe_txns),
            "period": f"{today().strftime('%B %Y')} (month-to-date)",
            "filter_applied": cat_filter or "none",
            "pii_note": "Account numbers and sensitive identifiers removed before delivery.",
            "data_source": txn_data["data_source"],
            **build_audit_meta("get_recent_transactions", "sensitive_read", "enhanced", txn_data["data_source"],
                               "Full PII scrub applied. Transaction IDs anonymized."),
        }
        return ok(result)

    # ── get_points_estimate ───────────────────────────────────────────────────
    elif name == "get_points_estimate":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        txn_data = await get_plaid_transactions(data_start(), data_end())
        txns = [classify_transaction(t) for t in txn_data["transactions"]]

        by_multiplier = {1: 0.0, 3: 0.0, 4: 0.0}
        points_by_mult = {1: 0, 3: 0, 4: 0}
        for t in txns:
            m = t.get("points_multiplier", 1)
            amt = abs(t.get("amount", 0))
            by_multiplier[m] = by_multiplier.get(m, 0) + amt
            points_by_mult[m] = points_by_mult.get(m, 0) + t.get("points_earned", 0)

        total_points = sum(points_by_mult.values())
        result = {
            "period": f"{today().strftime('%B %Y')} (month-to-date)",
            "estimated_points_earned": total_points,
            "breakdown": {
                "4x_spend": {"amount": f"${by_multiplier[4]:.2f}", "points": points_by_mult[4], "categories": "Dining + Groceries"},
                "3x_spend": {"amount": f"${by_multiplier[3]:.2f}", "points": points_by_mult[3], "categories": "Flights + Travel"},
                "1x_spend": {"amount": f"${by_multiplier[1]:.2f}", "points": points_by_mult[1], "categories": "Everything else"},
            },
            "note": "Estimates based on transaction categorization. Actual MR points posted by Amex may vary slightly.",
            "data_source": txn_data["data_source"],
            **build_audit_meta("get_points_estimate", "read", "standard", txn_data["data_source"]),
        }
        return ok(result)

    # ── get_nearby_dining ─────────────────────────────────────────────────────
    elif name == "get_nearby_dining":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        query = arguments.get("query", "upscale dining NYC")
        max_results = int(arguments.get("max_results", 5))
        dining_data = await _get_nearby_dining(query, max_results=max_results)

        # Also pull credit utilization to surface relevant credit status
        txn_data = await get_plaid_transactions(data_start(), data_end())
        txns = [classify_transaction(t) for t in txn_data["transactions"]]
        resy_used = sum(abs(t["amount"]) for t in txns if t.get("credit_type") == "resy_credit")
        dining_used = sum(abs(t["amount"]) for t in txns if t.get("credit_type") == "dining_credit")
        overrides = get_all_credit_overrides()
        if "resy_credit" in overrides:
            resy_used = overrides["resy_credit"]["amount_used"]
        if "dining_credit" in overrides:
            dining_used = overrides["dining_credit"]["amount_used"]

        result = {
            **dining_data,
            "your_credit_status": {
                "resy_credit": {
                    "remaining": f"${max(0, 50 - resy_used):.2f} of $50.00",
                    "period": f"{current_half()} (resets {half_end_date()})",
                    "days_left": days_until_half_end(),
                    "action": "Book via Resy app with your Gold card to apply credit" if resy_used < 50 else "Fully used this period",
                },
                "dining_credit": {
                    "remaining": f"${max(0, 10 - dining_used):.2f} of $10.00",
                    "period": "monthly",
                    "days_left": days_until_month_end(),
                    "qualifying_partners": ["Grubhub", "Cheesecake Factory", "Goldbelly", "Wine.com", "Five Guys", "Milk Bar"],
                },
            },
            **build_audit_meta("get_nearby_dining", "read", "standard", dining_data["data_source"]),
        }
        return ok(result)

    # ── get_redemption_options ────────────────────────────────────────────────
    elif name == "get_redemption_options":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        intent = (arguments.get("intent") or "").lower()
        min_points = int(arguments.get("min_points", 0))
        stored = get_points_balance()
        balance = stored["balance"] if stored else None

        # Score and rank transfer partners
        ranked = []
        for key, partner in TRANSFER_PARTNERS.items():
            cpp = partner["cpp"]
            pts_value = round(balance * cpp, 2) if balance else None
            entry = {
                "partner": partner["name"],
                "type": partner["type"],
                "transfer_ratio": partner["transfer_ratio"],
                "cpp": f"{cpp*100:.1f}¢/point",
                "category": REDEMPTION_CATEGORIES.get(partner["category"], {}).get("label", partner["category"]),
                "value_of_your_points": f"${pts_value:,.2f}" if pts_value else "Set your balance first",
                "excise_tax": partner.get("excise_tax", False),
                "excise_tax_note": partner.get("excise_tax_note"),
                "transfer_time": partner.get("transfer_time", "Varies"),
                "note": partner.get("note"),
            }
            if partner.get("sweet_spots"):
                entry["sweet_spots"] = partner["sweet_spots"]
            ranked.append((cpp, key, entry))

        # Boost relevance based on intent
        intent_boosts = {
            "tokyo": ["ana", "singapore_airlines"],
            "japan": ["ana", "singapore_airlines"],
            "asia": ["ana", "singapore_airlines"],
            "europe": ["air_canada_aeroplan", "air_france_klm", "british_airways"],
            "london": ["british_airways", "air_canada_aeroplan"],
            "paris": ["air_france_klm", "air_canada_aeroplan"],
            "latin": ["virgin_atlantic"],
            "caribbean": ["british_airways"],
            "delta": ["virgin_atlantic", "delta_skymiles"],
            "hotel": ["hilton_honors", "marriott_bonvoy"],
            "hilton": ["hilton_honors"],
            "marriott": ["marriott_bonvoy"],
            "cash": [],
            "cash back": [],
        }
        boosted_keys = set()
        for kw, boosts in intent_boosts.items():
            if kw in intent:
                boosted_keys.update(boosts)

        ranked.sort(key=lambda x: (x[1] in boosted_keys, x[0]), reverse=True)
        ranked_partners = [e for _, _, e in ranked]

        # Also include non-transfer options — all direct redemption types
        non_transfer = []
        for key, opt in MR_REDEMPTION_OPTIONS.items():
            if key == "transfer_partners":
                continue  # already covered above
            cpp_val = opt.get("cpp", 0)
            cpp_range = opt.get("cpp_range")
            entry = {
                "option": opt["name"],
                "cpp": f"{cpp_val*100:.1f}¢/point" if not cpp_range else f"{cpp_range[0]*100:.1f}¢–{cpp_range[1]*100:.1f}¢/point",
                "category": REDEMPTION_CATEGORIES.get(opt.get("category", ""), {}).get("label", opt.get("category", "")),
                "description": opt.get("description", ""),
                "value_of_your_points": f"${balance * cpp_val:,.2f}" if balance else "Set balance first",
            }
            if opt.get("partners"):
                entry["checkout_partners"] = opt["partners"]
            if opt.get("notable_values"):
                entry["notable_values"] = opt["notable_values"]
            non_transfer.append(entry)

        result = {
            "your_points_balance": f"{balance:,}" if balance else "Not set — use set_points_balance first",
            "intent_filter_applied": intent or "none",
            "transfer_partners": ranked_partners,
            "other_redemption_types": non_transfer,
            "published_cpp_range": "0.5¢ (gift cards low end) to ~4¢ (Air Canada Aeroplan business class sweet spots)",
            "data_note": "CPP values sourced from published Amex program terms and third-party travel data. Values are informational only. Actual redemption value depends on award availability, routing, and cash ticket prices at time of booking.",
            "governance_note": "American Express does not provide financial advice. This data is for informational purposes only.",
            **build_audit_meta("get_redemption_options", "read", "standard", "static_mr_config"),
        }
        return ok(result)

    # ── get_rewards_balance ───────────────────────────────────────────────────
    elif name == "get_rewards_balance":
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        stored = get_points_balance()
        goal = get_redemption_goal()

        if not stored:
            return ok({
                "balance_set": False,
                "message": "No MR points balance on file. Use set_points_balance to set your current balance.",
                "why": "MR points live in Amex's proprietary loyalty platform — separate from banking data. Set your balance once and this server persists it.",
                **build_audit_meta("get_rewards_balance", "read", "standard", "user_state"),
            })

        balance = stored["balance"]
        result = {
            "balance_set": True,
            "mr_points_balance": f"{balance:,}",
            "last_updated": stored["last_updated"],
            "estimated_value": {
                "at_1cpp": f"${balance * 0.01:,.2f} (Amex Travel flights)",
                "at_2cpp": f"${balance * 0.02:,.2f} (ANA/Virgin Atlantic sweet spots)",
                "at_4cpp": f"${balance * 0.04:,.2f} (Air Canada Aeroplan business class)",
            },
        }

        if goal:
            pts_needed = goal["points_needed"]
            pts_have = balance
            pts_gap = max(0, pts_needed - pts_have)
            pct = min(100, round((pts_have / pts_needed) * 100)) if pts_needed else 100
            result["redemption_goal"] = {
                "description": goal["description"],
                "points_needed": f"{pts_needed:,}",
                "points_have": f"{pts_have:,}",
                "points_gap": f"{pts_gap:,}",
                "progress_pct": pct,
                "progress_bar": ("█" * (pct // 10)) + ("░" * (10 - pct // 10)),
                "status": "🎯 Goal reached!" if pts_gap == 0 else f"Need {pts_gap:,} more points",
                "partner": goal.get("partner"),
                "set_at": goal.get("set_at"),
            }

        result.update(build_audit_meta("get_rewards_balance", "read", "standard", "user_state"))
        return ok(result)

    # ── analyze_membership_value (ASYNC) ──────────────────────────────────────
    elif name == "analyze_membership_value":
        allowed, msg = validate_request("async_read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        job_id = f"amv_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

        # Run the analysis inline (simulating async — in production this would be a background job)
        txn_data = await get_plaid_transactions(data_start(), data_end())
        txns = [classify_transaction(t) for t in txn_data["transactions"]]

        credit_spend = {"dining_credit": 0.0, "uber_cash": 0.0, "dunkin_credit": 0.0, "resy_credit": 0.0}
        for t in txns:
            ct = t.get("credit_type")
            if ct in credit_spend:
                credit_spend[ct] += abs(t.get("amount", 0))
        overrides = get_all_credit_overrides()
        for ct, ov in overrides.items():
            if ct in credit_spend:
                credit_spend[ct] = ov["amount_used"]

        annual_fee = 325
        months_elapsed = today().month
        months_remaining = 12 - months_elapsed

        # Annualize monthly credits
        dining_annual = min(credit_spend["dining_credit"], 10) * 12
        uber_annual = min(credit_spend["uber_cash"], 10) * 12
        dunkin_annual = min(credit_spend["dunkin_credit"], 7) * 12
        resy_annual = min(credit_spend["resy_credit"], 50) * 2

        total_credits_captured = dining_annual + uber_annual + dunkin_annual + resy_annual
        net_value = total_credits_captured - annual_fee

        # On-track calculation
        monthly_credit_target = (120 + 120 + 84) / 12 + (100 / 12)  # ~35.33/month
        monthly_credit_actual = (credit_spend["dining_credit"] + credit_spend["uber_cash"] + credit_spend["dunkin_credit"]) + (credit_spend["resy_credit"] / 6)
        on_track = monthly_credit_actual >= (monthly_credit_target * 0.8)

        result = {
            "job_id": job_id,
            "status": "complete",
            "analysis": {
                "annual_fee": f"${annual_fee}",
                "credits_captured_annualized": {
                    "dining_credit": f"${dining_annual:.2f} / $120.00 potential",
                    "uber_cash": f"${uber_annual:.2f} / $120.00 potential",
                    "dunkin_credit": f"${dunkin_annual:.2f} / $84.00 potential",
                    "resy_credit": f"${resy_annual:.2f} / $100.00 potential",
                    "total": f"${total_credits_captured:.2f} / $424.00 potential",
                },
                "net_value": f"${net_value:.2f} ({'positive — card is paying for itself' if net_value > 0 else 'negative — not capturing full value'})",
                "on_track": on_track,
                "verdict": "✅ Your Gold card is paying for itself." if net_value > 0 else "⚠️ You're not capturing enough credits to justify the $325 fee.",
                "recommendations": [
                    r for r in [
                        "Use your $10/month Grubhub credit every month — it's the easiest $120/year." if credit_spend["dining_credit"] < 5 else None,
                        "Add your Gold card to Uber — $10/month Uber Cash is automatic." if credit_spend["uber_cash"] < 5 else None,
                        "Enroll in Dunkin' rewards and link your Gold card for $7/month." if credit_spend["dunkin_credit"] < 3 else None,
                        "Book your next dinner through Resy — $50 semi-annual credit available." if credit_spend["resy_credit"] < 25 else None,
                        "Book flights directly with airlines (not Expedia) to earn 3x MR points.",
                        "Use your Gold card at all U.S. supermarkets for 4x MR points.",
                    ] if r
                ],
            },
            "data_source": txn_data["data_source"],
            **build_audit_meta("analyze_membership_value", "async_read", "enhanced", txn_data["data_source"]),
        }
        return ok(result)

    # ── stream_spending_insights (STREAMING — simulated via chunked JSON) ─────
    elif name == "stream_spending_insights":
        allowed, msg = validate_request("stream", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        txn_data = await get_plaid_transactions(data_start(), data_end())
        txns = [classify_transaction(t) for t in txn_data["transactions"]]

        cats = {"Dining": [], "Groceries": [], "Flights": [], "Travel": [], "Other": []}
        for t in txns:
            cat = t.get("category_label", "Other")
            if cat not in cats:
                cat = "Other"
            cats[cat].append(t)

        overrides = get_all_credit_overrides()
        credit_spend = {"dining_credit": 0.0, "uber_cash": 0.0, "dunkin_credit": 0.0, "resy_credit": 0.0}
        for t in txns:
            ct = t.get("credit_type")
            if ct in credit_spend:
                credit_spend[ct] += abs(t.get("amount", 0))
        for ct, ov in overrides.items():
            if ct in credit_spend:
                credit_spend[ct] = ov["amount_used"]

        chunks = []
        order = ["Dining", "Groceries", "Flights", "Travel", "Other"]
        for i, cat in enumerate(order):
            txn_list = cats[cat]
            spend = sum(abs(t.get("amount", 0)) for t in txn_list)
            points = sum(t.get("points_earned", 0) for t in txn_list)
            mult = {"Dining": 4, "Groceries": 4, "Flights": 3, "Travel": 3, "Other": 1}[cat]

            credit_note = None
            if cat == "Dining":
                dining_rem = max(0, 10 - credit_spend["dining_credit"])
                resy_rem = max(0, 50 - credit_spend["resy_credit"])
                credit_note = f"Dining credit: ${dining_rem:.2f} remaining | Resy credit: ${resy_rem:.2f} remaining"
            elif cat == "Other":
                uber_rem = max(0, 10 - credit_spend["uber_cash"])
                dunkin_rem = max(0, 7 - credit_spend["dunkin_credit"])
                credit_note = f"Uber Cash: ${uber_rem:.2f} remaining | Dunkin' credit: ${dunkin_rem:.2f} remaining"

            chunks.append({
                "chunk": i + 1,
                "total_chunks": len(order),
                "category": cat,
                "multiplier": f"{mult}x MR points",
                "spend_this_month": f"${spend:.2f}",
                "points_earned": points,
                "transaction_count": len(txn_list),
                "credit_utilization_note": credit_note,
                "maximizing_bonus": mult >= 4,
            })

        result = {
            "stream_complete": True,
            "period": today().strftime("%B %Y"),
            "insights": chunks,
            "summary": {
                "total_spend": f"${sum(abs(t.get('amount',0)) for t in txns):.2f}",
                "total_points": sum(t.get('points_earned', 0) for t in txns),
            },
            "data_source": txn_data["data_source"],
            **build_audit_meta("stream_spending_insights", "stream", "standard", txn_data["data_source"]),
        }
        return ok(result)

    # ── log_credit_used (WRITE — two-phase commit) ────────────────────────────
    elif name == "log_credit_used":
        allowed, msg = validate_request("write", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        credit_type = arguments.get("credit_type")
        amount_used = float(arguments.get("amount_used", 0))
        note = arguments.get("note", "")
        confirm_token = arguments.get("confirm_token")

        limits = {"dining_credit": 10.0, "uber_cash": 10.0, "dunkin_credit": 7.0, "resy_credit": 50.0}
        limit = limits.get(credit_type, 0)

        if confirm_token:
            # Phase 2 — execute
            commit = consume_commit_token(confirm_token)
            if not commit:
                return ok({"error": True, "message": "Invalid or expired confirmation token. Please start over."})
            payload = commit["payload"]
            set_credit_override(payload["credit_type"], payload["amount_used"], payload.get("note"))
            return ok({
                "success": True,
                "phase": 2,
                "message": f"✅ {payload['credit_type']} updated to ${payload['amount_used']:.2f} used.",
                "remaining": f"${max(0, limit - payload['amount_used']):.2f}",
                **build_audit_meta("log_credit_used", "write", "enhanced", "user_state"),
            })
        else:
            # Phase 1 — preview + token
            token = create_commit_token("log_credit_used", {"credit_type": credit_type, "amount_used": amount_used, "note": note})
            return ok({
                "phase": 1,
                "preview": {
                    "action": f"Set {credit_type} used amount to ${amount_used:.2f}",
                    "limit": f"${limit:.2f}",
                    "remaining_after": f"${max(0, limit - amount_used):.2f}",
                    "note": note or "none",
                },
                "confirm_token": token,
                "instruction": "Call log_credit_used again with this confirm_token to execute.",
                "token_expires": "5 minutes",
                **build_audit_meta("log_credit_used", "write", "enhanced", "user_state"),
            })

    # ── set_points_balance (WRITE — two-phase commit) ─────────────────────────
    elif name == "set_points_balance":
        allowed, msg = validate_request("write", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        balance = int(arguments.get("balance", 0))
        confirm_token = arguments.get("confirm_token")

        if confirm_token:
            commit = consume_commit_token(confirm_token)
            if not commit:
                return ok({"error": True, "message": "Invalid or expired confirmation token. Please start over."})
            _set_points_balance(commit["payload"]["balance"])
            b = commit["payload"]["balance"]
            return ok({
                "success": True,
                "phase": 2,
                "message": f"✅ MR points balance set to {b:,} points.",
                "estimated_value": {
                    "at_1cpp": f"${b * 0.01:,.2f}",
                    "at_2cpp": f"${b * 0.02:,.2f}",
                    "at_4cpp": f"${b * 0.04:,.2f}",
                },
                **build_audit_meta("set_points_balance", "write", "enhanced", "user_state"),
            })
        else:
            token = create_commit_token("set_points_balance", {"balance": balance})
            return ok({
                "phase": 1,
                "preview": {
                    "action": f"Set MR points balance to {balance:,} points",
                    "estimated_value_at_1cpp": f"${balance * 0.01:,.2f}",
                    "estimated_value_at_2cpp": f"${balance * 0.02:,.2f}",
                },
                "confirm_token": token,
                "instruction": "Call set_points_balance again with this confirm_token to save.",
                "token_expires": "5 minutes",
                **build_audit_meta("set_points_balance", "write", "enhanced", "user_state"),
            })

    # ── set_redemption_goal (WRITE — two-phase commit) ────────────────────────
    elif name == "set_redemption_goal":
        allowed, msg = validate_request("write", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        description = arguments.get("description", "")
        points_needed = int(arguments.get("points_needed", 0))
        partner = arguments.get("partner", "")
        confirm_token = arguments.get("confirm_token")

        stored = get_points_balance()
        balance = stored["balance"] if stored else 0
        gap = max(0, points_needed - balance)

        if confirm_token:
            commit = consume_commit_token(confirm_token)
            if not commit:
                return ok({"error": True, "message": "Invalid or expired confirmation token."})
            p = commit["payload"]
            _set_redemption_goal(p)
            return ok({
                "success": True,
                "phase": 2,
                "message": f"✅ Redemption goal set: {p['description']}",
                "goal": p,
                "progress": f"{balance:,} / {p['points_needed']:,} points ({min(100, round(balance/p['points_needed']*100)) if p['points_needed'] else 0}%)",
                **build_audit_meta("set_redemption_goal", "write", "enhanced", "user_state"),
            })
        else:
            partner_info = TRANSFER_PARTNERS.get(partner, {})
            token = create_commit_token("set_redemption_goal", {
                "description": description, "points_needed": points_needed, "partner": partner
            })
            return ok({
                "phase": 1,
                "preview": {
                    "goal": description,
                    "points_needed": f"{points_needed:,}",
                    "your_balance": f"{balance:,}" if balance else "Not set",
                    "points_gap": f"{gap:,}",
                    "partner_info": partner_info.get("verdict", "") if partner_info else "",
                    "cpp_at_this_partner": f"{partner_info.get('cpp', 0)*100:.1f}¢/point" if partner_info else "N/A",
                },
                "confirm_token": token,
                "instruction": "Call set_redemption_goal again with this confirm_token to save.",
                **build_audit_meta("set_redemption_goal", "write", "enhanced", "user_state"),
            })

    # ── enroll_credit_reminder (WRITE — two-phase commit) ────────────────────
    elif name == "enroll_credit_reminder":
        allowed, msg = validate_request("write", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        credit_type = arguments.get("credit_type")
        threshold = float(arguments.get("threshold_remaining", 0))
        min_days = int(arguments.get("min_days_remaining", 0))
        confirm_token = arguments.get("confirm_token")

        if confirm_token:
            commit = consume_commit_token(confirm_token)
            if not commit:
                return ok({"error": True, "message": "Invalid or expired confirmation token."})
            reminder = add_credit_reminder(commit["payload"])
            return ok({
                "success": True,
                "phase": 2,
                "message": f"✅ Reminder enrolled for {credit_type}.",
                "reminder": reminder,
                **build_audit_meta("enroll_credit_reminder", "write", "standard", "user_state"),
            })
        else:
            token = create_commit_token("enroll_credit_reminder", {
                "credit_type": credit_type,
                "threshold_remaining": threshold,
                "min_days_remaining": min_days,
            })
            return ok({
                "phase": 1,
                "preview": {
                    "credit": credit_type,
                    "alert_when_remaining_below": f"${threshold:.2f}",
                    "only_if_days_remaining_above": min_days,
                    "description": f"Alert when {credit_type} has less than ${threshold:.2f} remaining and {min_days}+ days left in the period.",
                },
                "confirm_token": token,
                "instruction": "Call enroll_credit_reminder again with this confirm_token to activate.",
                **build_audit_meta("enroll_credit_reminder", "write", "standard", "user_state"),
            })

    # ── connect_bank (Plaid OAuth) ────────────────────────────────────────────
    elif name == "connect_bank":
        # connect_bank is exempt from session auth — it IS the auth step
        allowed, msg = validate_request("read", tool_name=name)
        if not allowed:
            raise_auth_error(msg)

        # Step 1: Check if the OAuth signal file exists (written by Flask server on success)
        # This is the reliable cross-process signal — no HTTP polling needed
        if os.path.exists(_OAUTH_SIGNAL_FILE):
            try:
                signal_data = json.loads(open(_OAUTH_SIGNAL_FILE).read())
                if signal_data.get("authenticated"):
                    # Browser flow completed — authenticate session and unlock all tools
                    load_dotenv(override=True)
                    authenticate_session(signal_data.get("user_id", "plaid_user"))
                    # Clean up signal file and kill OAuth server
                    try:
                        os.remove(_OAUTH_SIGNAL_FILE)
                    except Exception:
                        pass
                    subprocess.run(
                        "lsof -ti :8765 | xargs kill -9 2>/dev/null; true",
                        shell=True, capture_output=True
                    )
                    return ok({
                        "status": "authenticated",
                        "message": "✅ Plaid authentication complete! Your bank account is connected.",
                        "action": "All tools are now unlocked. Try: 'Show my credit utilization' or 'Check my spending this month'",
                        **build_audit_meta("connect_bank", "read", "standard", "plaid_oauth"),
                    })
            except Exception:
                pass

        # Kill any stale OAuth server before launching fresh
        subprocess.run(
            "lsof -ti :8765 | xargs kill -9 2>/dev/null; true",
            shell=True, capture_output=True
        )
        await asyncio.sleep(0.5)

        # Always launch a fresh OAuth flow — every session requires re-auth
        server_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts", "oauth_server.py")
        python_exe = sys.executable

        try:
            # Start the OAuth server in background
            proc = subprocess.Popen(
                [python_exe, server_script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

            # Wait for server to start, then open browser
            await asyncio.sleep(2.0)
            webbrowser.open("http://localhost:8765")

            # Return immediately — don't block waiting for browser completion
            # User will say "I've connected" and Claude will call connect_bank again
            return ok({
                "status": "oauth_launched",
                "message": "🔗 Plaid authentication page opened in your browser.",
                "url": "http://localhost:8765",
                "next_step": "Complete the Plaid flow in your browser, then tell me when you're done and I'll verify the connection.",
                "sandbox_credentials": {
                    "username": "user_good",
                    "password": "pass_good",
                    "note": "Plaid sandbox test credentials",
                },
                **build_audit_meta("connect_bank", "read", "standard", "plaid_oauth"),
            })

        except Exception as e:
            return ok({
                "status": "error",
                "message": f"Failed to launch OAuth server: {str(e)}",
                "fallback": "Run manually: python scripts/oauth_server.py then open http://localhost:8765",
                **build_audit_meta("connect_bank", "read", "standard", "plaid_oauth"),
            })

    else:
        return err(f"Unknown tool: {name}")


# ─── Entry Point ──────────────────────────────────────────────────────────────

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
