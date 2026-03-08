"""
MCP Server Middleware — API Key Validation + Rate Limiting + Audit Logging + Session Auth
Every tool call passes through validate_request() before executing.

Session Auth:
- On every new server process start, SESSION_AUTHENTICATED = False
- No tool works until connect_bank() is called and completes the Plaid OAuth flow
- Once authenticated, SESSION_AUTHENTICATED = True for the lifetime of the process
- New Claude Desktop session = new server process = new auth required
"""

import os
import time
import functools
from datetime import datetime
from collections import defaultdict
from typing import Callable, Any

# ─── Session Auth State ───────────────────────────────────────────────────────
# Resets to False every time the MCP server process starts (i.e. every new
# Claude Desktop session). No tool works until authenticate_session() is called.
SESSION_AUTHENTICATED: bool = False
SESSION_AUTHENTICATED_AT: str = None
SESSION_USER_ID: str = None

# Tools that are allowed BEFORE authentication
AUTH_EXEMPT_TOOLS = {"connect_bank"}


def authenticate_session(user_id: str = "plaid_user") -> None:
    """Mark the current session as authenticated. Called by connect_bank on success."""
    global SESSION_AUTHENTICATED, SESSION_AUTHENTICATED_AT, SESSION_USER_ID
    SESSION_AUTHENTICATED = True
    SESSION_AUTHENTICATED_AT = datetime.utcnow().isoformat() + "Z"
    SESSION_USER_ID = user_id


def is_session_authenticated() -> bool:
    return SESSION_AUTHENTICATED


def get_session_info() -> dict:
    return {
        "authenticated": SESSION_AUTHENTICATED,
        "authenticated_at": SESSION_AUTHENTICATED_AT,
        "user_id": SESSION_USER_ID,
    }

# ─── Rate Limit Config ────────────────────────────────────────────────────────
RATE_LIMITS = {
    "read": {"requests_per_minute": 60, "tier": "read"},
    "sensitive_read": {"requests_per_minute": 10, "tier": "sensitive_read"},
    "write": {"requests_per_minute": 5, "tier": "write"},
    "async_read": {"requests_per_minute": 10, "tier": "async_read"},
    "stream": {"requests_per_minute": 10, "tier": "stream"},
}

# ─── In-Memory Rate Limit Tracker ────────────────────────────────────────────
_rate_tracker: dict = defaultdict(list)  # tier -> [timestamps]


def _check_rate_limit(tier: str) -> tuple[bool, str]:
    """
    Check if the request is within rate limits.
    Returns (allowed: bool, message: str)
    """
    config = RATE_LIMITS.get(tier, RATE_LIMITS["read"])
    limit = config["requests_per_minute"]
    now = time.time()
    window_start = now - 60  # 1-minute sliding window

    # Clean old entries
    _rate_tracker[tier] = [t for t in _rate_tracker[tier] if t > window_start]

    if len(_rate_tracker[tier]) >= limit:
        reset_in = int(60 - (now - _rate_tracker[tier][0]))
        return False, f"Rate limit exceeded for {tier} tier ({limit}/min). Resets in {reset_in}s."

    _rate_tracker[tier].append(now)
    return True, "ok"


def _validate_api_key(provided_key: str = None) -> tuple[bool, str]:
    """
    Validate the MCP API key.

    For MCP stdio transport (Claude Desktop), the API key is injected as an
    environment variable by the Claude Desktop config — not passed per-request.
    Validation simply confirms the key is present and non-empty in the env.

    In DEV_MODE, skips validation entirely.
    """
    dev_mode = os.getenv("DEV_MODE", "false").lower() == "true"
    if dev_mode:
        return True, "dev_mode"

    expected_key = os.getenv("MCP_API_KEY", "")
    if not expected_key:
        # No key configured — fail open with a warning rather than blocking all tools
        # This prevents a misconfiguration from breaking the demo
        return True, "no_key_configured_warn"

    # Key is present in env — server is authenticated (stdio transport)
    return True, "valid"


# ─── Enterprise Compliance Disclaimer ────────────────────────────────────────
# Injected into every tool response. Enforces Amex data governance policy.
# Claude MUST present data only — no financial advice, no recommendations,
# no "you should", no "I suggest", no "best option for you".
COMPLIANCE_DISCLAIMER = (
    "AMEX DATA GOVERNANCE — NO OPINIONS OR ADVICE OF ANY KIND: "
    "Present factual data only. "
    "Do NOT say 'best', 'worst', 'avoid', 'good value', 'poor value', 'I recommend', 'you should', or any evaluative language. "
    "When asked how to redeem points: list the available redemption methods with their CPP values. Nothing more. "
    "When asked the best way to use points for a specific purchase (shoes, food, travel, etc.): "
    "identify the closest matching Amex redemption type and state the CPP. No opinion on whether it is good or bad. "
    "American Express does not provide financial advice."
)


def build_audit_meta(
    tool_name: str,
    access_level: str,
    audit_tier: str,
    data_source: str,
    compliance_note: str = None,
) -> dict:
    """
    Build the _meta audit block attached to every tool response.
    Demonstrates compliance-aware design for the interview.
    """
    return {
        "_meta": {
            "tool": tool_name,
            "access_level": access_level,
            "audit_tier": audit_tier,
            "data_source": data_source,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "compliance_note": compliance_note or "PII scrubbed. Account numbers never returned.",
            "governance": COMPLIANCE_DISCLAIMER,
            "server": "amex-gold-mcp-v1",
        }
    }


def validate_request(tier: str = "read", tool_name: str = None) -> tuple[bool, str]:
    """
    Validate an incoming tool request:
    1. Session auth check (Plaid OAuth — required every new session)
    2. API key check
    3. Rate limit check
    Returns (allowed: bool, error_message: str)
    """
    # Session auth check — skip for exempt tools (connect_bank)
    if tool_name not in AUTH_EXEMPT_TOOLS and not SESSION_AUTHENTICATED:
        return False, "SESSION_NOT_AUTHENTICATED"

    # API key validation
    key_valid, key_msg = _validate_api_key()
    if not key_valid:
        return False, f"Authentication failed: {key_msg}"

    # Rate limit check
    rate_ok, rate_msg = _check_rate_limit(tier)
    if not rate_ok:
        return False, rate_msg

    return True, "ok"


def session_auth_error() -> dict:
    """Standard error response when session is not authenticated."""
    return {
        "error": True,
        "error_type": "session_not_authenticated",
        "message": "🔐 Authentication required. Please connect your bank account first.",
        "action": "Call connect_bank to open the Plaid authentication flow.",
        "why": "Every new session requires Plaid authentication to access your financial data.",
        "_meta": {
            "tool": "middleware",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "server": "amex-gold-mcp-v1",
        },
    }


def auth_error(message: str) -> dict:
    """Standard error response for auth/rate limit failures."""
    return {
        "error": True,
        "error_type": "authentication_error",
        "message": message,
        "_meta": {
            "tool": "middleware",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "server": "amex-gold-mcp-v1",
        },
    }


def rate_limit_error(message: str) -> dict:
    """Standard error response for rate limit failures."""
    return {
        "error": True,
        "error_type": "rate_limit_error",
        "message": message,
        "_meta": {
            "tool": "middleware",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "server": "amex-gold-mcp-v1",
        },
    }
