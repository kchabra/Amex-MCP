"""
Update Claude Desktop config with credentials from .env
Run this after filling in your .env file.

Usage:
    python scripts/update_claude_config.py
"""

import os
import json
from dotenv import load_dotenv

load_dotenv()

CLAUDE_CONFIG_PATH = os.path.expanduser(
    "~/Library/Application Support/Claude/claude_desktop_config.json"
)

def main():
    # Read current values from .env
    mcp_api_key = os.getenv("MCP_API_KEY", "")
    plaid_client_id = os.getenv("PLAID_CLIENT_ID", "")
    plaid_secret = os.getenv("PLAID_SECRET", "")
    plaid_env = os.getenv("PLAID_ENV", "sandbox")
    plaid_access_token = os.getenv("PLAID_ACCESS_TOKEN", "")
    google_places_key = os.getenv("GOOGLE_PLACES_API_KEY", "")
    dev_mode = os.getenv("DEV_MODE", "true")

    print("\n=== Amex Gold MCP — Claude Desktop Config Updater ===\n")

    # Check what's set
    checks = [
        ("MCP_API_KEY", mcp_api_key),
        ("PLAID_CLIENT_ID", plaid_client_id),
        ("PLAID_SECRET", plaid_secret),
        ("PLAID_ACCESS_TOKEN", plaid_access_token),
        ("GOOGLE_PLACES_API_KEY", google_places_key),
    ]
    all_set = True
    for name, val in checks:
        if val:
            print(f"  ✅ {name}: {val[:8]}...")
        else:
            print(f"  ⚠️  {name}: NOT SET (will use mock data for this)")
            all_set = False

    # Determine DEV_MODE — only disable if all keys are present
    if all_set:
        dev_mode = "false"
        print("\n  ✅ All keys present — setting DEV_MODE=false (full API key validation enabled)")
    else:
        dev_mode = "true"
        print("\n  ℹ️  Some keys missing — keeping DEV_MODE=true (mock data fallback active)")

    # Read existing Claude config
    with open(CLAUDE_CONFIG_PATH, "r") as f:
        config = json.load(f)

    # Update the amex-gold server env block
    config["mcpServers"]["amex-gold"]["env"] = {
        "MCP_API_KEY": mcp_api_key,
        "DEV_MODE": dev_mode,
        "PLAID_CLIENT_ID": plaid_client_id,
        "PLAID_SECRET": plaid_secret,
        "PLAID_ENV": plaid_env,
        "PLAID_ACCESS_TOKEN": plaid_access_token,
        "GOOGLE_PLACES_API_KEY": google_places_key,
    }

    # Write back
    with open(CLAUDE_CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)

    print(f"\n  ✅ Claude Desktop config updated at:")
    print(f"     {CLAUDE_CONFIG_PATH}")
    print("\n  ⚡ Restart Claude Desktop to apply changes.\n")


if __name__ == "__main__":
    main()
