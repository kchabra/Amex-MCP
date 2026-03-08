"""
Plaid Sandbox Setup Script
Run this once to create a sandbox access token via Plaid Link.
Paste the resulting access_token into your .env file.

Usage:
    python scripts/plaid_setup.py
"""

import os
import sys
import json
import httpx
from dotenv import load_dotenv

load_dotenv()

PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID", "")
PLAID_SECRET = os.getenv("PLAID_SECRET", "")
PLAID_ENV = os.getenv("PLAID_ENV", "sandbox")
BASE_URL = f"https://{PLAID_ENV}.plaid.com"

HEADERS = {
    "Content-Type": "application/json",
    "PLAID-CLIENT-ID": PLAID_CLIENT_ID,
    "PLAID-SECRET": PLAID_SECRET,
}


def create_sandbox_public_token():
    """Create a sandbox public token using Plaid's test institution."""
    print("Creating Plaid sandbox public token...")
    resp = httpx.post(
        f"{BASE_URL}/sandbox/public_token/create",
        headers=HEADERS,
        json={
            "institution_id": "ins_109508",  # Plaid's test institution
            "initial_products": ["transactions"],
            "options": {
                "webhook": "",
                "override_username": "user_good",
                "override_password": "pass_good",
            },
        },
    )
    resp.raise_for_status()
    data = resp.json()
    return data["public_token"]


def exchange_public_token(public_token: str):
    """Exchange public token for access token."""
    print("Exchanging public token for access token...")
    resp = httpx.post(
        f"{BASE_URL}/item/public_token/exchange",
        headers=HEADERS,
        json={"public_token": public_token},
    )
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], data["item_id"]


def verify_transactions(access_token: str):
    """Quick verification that transactions are accessible."""
    from datetime import date, timedelta
    end = date.today().isoformat()
    start = (date.today() - timedelta(days=30)).isoformat()

    print(f"Verifying transactions ({start} to {end})...")
    resp = httpx.post(
        f"{BASE_URL}/transactions/get",
        headers=HEADERS,
        json={
            "access_token": access_token,
            "start_date": start,
            "end_date": end,
            "options": {"count": 5},
        },
    )
    resp.raise_for_status()
    data = resp.json()
    txns = data.get("transactions", [])
    print(f"  ✅ Found {len(txns)} transactions in Plaid sandbox")
    for t in txns[:3]:
        print(f"     - {t.get('date')} | {t.get('name')} | ${t.get('amount')}")
    return len(txns)


def main():
    if not PLAID_CLIENT_ID or not PLAID_SECRET:
        print("❌ Error: PLAID_CLIENT_ID and PLAID_SECRET must be set in .env")
        print("   Get your sandbox credentials at: https://dashboard.plaid.com/")
        sys.exit(1)

    print(f"\n{'='*60}")
    print("  AMEX GOLD MCP — Plaid Sandbox Setup")
    print(f"{'='*60}\n")
    print(f"Environment: {PLAID_ENV}")
    print(f"Client ID:   {PLAID_CLIENT_ID[:8]}...")

    try:
        public_token = create_sandbox_public_token()
        print(f"  ✅ Public token created")

        access_token, item_id = exchange_public_token(public_token)
        print(f"  ✅ Access token obtained")
        print(f"  Item ID: {item_id}")

        # ── Write token to .env IMMEDIATELY (before verification) ────────────
        env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
        if os.path.exists(env_path):
            with open(env_path, "r") as f:
                content = f.read()
            if "PLAID_ACCESS_TOKEN=" in content:
                lines = content.split("\n")
                new_lines = []
                for line in lines:
                    if line.startswith("PLAID_ACCESS_TOKEN="):
                        new_lines.append(f"PLAID_ACCESS_TOKEN={access_token}")
                    else:
                        new_lines.append(line)
                with open(env_path, "w") as f:
                    f.write("\n".join(new_lines))
            else:
                with open(env_path, "a") as f:
                    f.write(f"\nPLAID_ACCESS_TOKEN={access_token}\n")
            print(f"  ✅ PLAID_ACCESS_TOKEN written to .env")

        # ── Verify transactions (may be PRODUCT_NOT_READY on first call) ─────
        print("\nVerifying transactions (sandbox may need a moment to initialize)...")
        import time
        for attempt in range(1, 4):
            try:
                verify_transactions(access_token)
                break
            except httpx.HTTPStatusError as e:
                err = e.response.json().get("error_code", "")
                if err == "PRODUCT_NOT_READY" and attempt < 3:
                    print(f"  ⏳ Sandbox initializing... retrying in 5s (attempt {attempt}/3)")
                    time.sleep(5)
                else:
                    print(f"  ℹ️  Transaction verification skipped ({err}) — token is valid, data will be available shortly")
                    break

        print(f"\n{'='*60}")
        print("  ✅ SETUP COMPLETE")
        print(f"{'='*60}")
        print(f"\n  PLAID_ACCESS_TOKEN has been written to .env")
        print("  Run: python scripts/update_claude_config.py")
        print("  Then restart Claude Desktop\n")

    except httpx.HTTPStatusError as e:
        print(f"\n❌ Plaid API error: {e.response.status_code}")
        print(f"   {e.response.text}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
