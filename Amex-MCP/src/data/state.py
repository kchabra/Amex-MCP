"""
Server-side state management for the Amex Gold MCP Server.
Stores user-set data that can't be pulled from external APIs:
  - MR points balance (set via set_points_balance)
  - Credit utilization overrides (set via log_credit_used)
  - Redemption goals (set via set_redemption_goal)
  - Credit reminders (set via enroll_credit_reminder)
  - Pending two-phase commit tokens
"""

import time
import secrets
from datetime import datetime, date
from typing import Optional

# ─── In-Memory State ──────────────────────────────────────────────────────────
# In production this would be a database. For the demo, in-memory is fine.

_state = {
    # MR Points balance — set by user via set_points_balance
    "mr_points_balance": None,
    "mr_points_last_updated": None,

    # Credit utilization overrides — keyed by credit_type
    # e.g. {"resy_credit": {"used": 30.00, "manually_set": True, "updated_at": "..."}}
    "credit_overrides": {},

    # Redemption goal
    "redemption_goal": None,

    # Credit reminders — list of reminder configs
    "credit_reminders": [],

    # Pending two-phase commit tokens
    # token -> {"action": str, "payload": dict, "expires_at": float}
    "pending_commits": {},
}


# ─── MR Points ────────────────────────────────────────────────────────────────

def get_points_balance() -> Optional[dict]:
    """Return stored MR points balance or None if not set."""
    if _state["mr_points_balance"] is None:
        return None
    return {
        "balance": _state["mr_points_balance"],
        "last_updated": _state["mr_points_last_updated"],
    }


def set_points_balance(balance: int, updated_at: str = None) -> dict:
    """Persist MR points balance."""
    _state["mr_points_balance"] = balance
    _state["mr_points_last_updated"] = updated_at or datetime.utcnow().isoformat() + "Z"
    return get_points_balance()


# ─── Credit Overrides ─────────────────────────────────────────────────────────

def get_credit_override(credit_type: str) -> Optional[dict]:
    """Return manual override for a credit type, or None."""
    return _state["credit_overrides"].get(credit_type)


def set_credit_override(credit_type: str, amount_used: float, note: str = None) -> dict:
    """Set manual credit utilization override."""
    override = {
        "credit_type": credit_type,
        "amount_used": amount_used,
        "manually_set": True,
        "note": note,
        "updated_at": datetime.utcnow().isoformat() + "Z",
    }
    _state["credit_overrides"][credit_type] = override
    return override


def get_all_credit_overrides() -> dict:
    return _state["credit_overrides"]


# ─── Redemption Goal ──────────────────────────────────────────────────────────

def get_redemption_goal() -> Optional[dict]:
    return _state["redemption_goal"]


def set_redemption_goal(goal: dict) -> dict:
    _state["redemption_goal"] = {
        **goal,
        "set_at": datetime.utcnow().isoformat() + "Z",
    }
    return _state["redemption_goal"]


# ─── Credit Reminders ─────────────────────────────────────────────────────────

def get_credit_reminders() -> list:
    return _state["credit_reminders"]


def add_credit_reminder(reminder: dict) -> dict:
    reminder["id"] = secrets.token_hex(4)
    reminder["created_at"] = datetime.utcnow().isoformat() + "Z"
    _state["credit_reminders"].append(reminder)
    return reminder


# ─── Two-Phase Commit Tokens ──────────────────────────────────────────────────

def create_commit_token(action: str, payload: dict, ttl_seconds: int = 300) -> str:
    """
    Create a pending commit token for a write operation.
    Returns the token string. Token expires after ttl_seconds (default 5 min).
    """
    token = secrets.token_urlsafe(16)
    _state["pending_commits"][token] = {
        "action": action,
        "payload": payload,
        "expires_at": time.time() + ttl_seconds,
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
    return token


def consume_commit_token(token: str) -> Optional[dict]:
    """
    Validate and consume a commit token.
    Returns the pending commit dict if valid, None if expired or not found.
    Removes the token after consumption (one-time use).
    """
    commit = _state["pending_commits"].get(token)
    if not commit:
        return None
    if time.time() > commit["expires_at"]:
        del _state["pending_commits"][token]
        return None
    del _state["pending_commits"][token]
    return commit


def peek_commit_token(token: str) -> Optional[dict]:
    """Check a token without consuming it."""
    commit = _state["pending_commits"].get(token)
    if not commit:
        return None
    if time.time() > commit["expires_at"]:
        del _state["pending_commits"][token]
        return None
    return commit
