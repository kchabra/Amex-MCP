"""
Plaid OAuth Server — Local web server for Plaid Link authentication flow.

This runs a local Flask server that:
1. Serves a Plaid Link page (opens in browser)
2. Creates a Plaid Link token
3. Handles the OAuth callback (public_token → access_token exchange)
4. Writes the access token to .env
5. Signals the MCP server that auth is complete

Usage:
    python scripts/oauth_server.py

Then open http://localhost:8765 in your browser to complete Plaid Link.
"""

import os
import sys
import json
import threading
import webbrowser
from pathlib import Path
from datetime import datetime

import httpx
from dotenv import load_dotenv, set_key

# Load env from project root
ROOT = Path(__file__).parent.parent
ENV_PATH = ROOT / ".env"
load_dotenv(ENV_PATH)

PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID", "")
PLAID_SECRET = os.getenv("PLAID_SECRET", "")
PLAID_ENV = os.getenv("PLAID_ENV", "sandbox")
BASE_URL = f"https://{PLAID_ENV}.plaid.com"
CALLBACK_PORT = 8765
REDIRECT_URI = f"http://localhost:{CALLBACK_PORT}/callback"

# Session state (in-memory, single-user)
_session = {
    "link_token": None,
    "access_token": None,
    "authenticated": False,
    "error": None,
}

# ─── Plaid API Helpers ────────────────────────────────────────────────────────

def _plaid_headers():
    return {
        "Content-Type": "application/json",
        "PLAID-CLIENT-ID": PLAID_CLIENT_ID,
        "PLAID-SECRET": PLAID_SECRET,
    }


def create_link_token(user_id: str = "amex-gold-demo-user") -> str:
    """Create a Plaid Link token for the OAuth flow."""
    resp = httpx.post(
        f"{BASE_URL}/link/token/create",
        headers=_plaid_headers(),
        json={
            "user": {"client_user_id": user_id},
            "client_name": "Amex Gold MCP",
            "products": ["transactions"],
            "country_codes": ["US"],
            "language": "en",
            "redirect_uri": REDIRECT_URI if PLAID_ENV != "sandbox" else None,
        },
    )
    resp.raise_for_status()
    return resp.json()["link_token"]


def exchange_public_token(public_token: str) -> str:
    """Exchange public token for access token."""
    resp = httpx.post(
        f"{BASE_URL}/item/public_token/exchange",
        headers=_plaid_headers(),
        json={"public_token": public_token},
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


# Path to the session auth signal file — read by MCP server to detect completion
AUTH_SIGNAL_FILE = ROOT / ".oauth_session"


def write_access_token(access_token: str):
    """Write access token to .env file."""
    content = ENV_PATH.read_text()
    lines = content.split("\n")
    new_lines = []
    found = False
    for line in lines:
        if line.startswith("PLAID_ACCESS_TOKEN="):
            new_lines.append(f"PLAID_ACCESS_TOKEN={access_token}")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"PLAID_ACCESS_TOKEN={access_token}")
    ENV_PATH.write_text("\n".join(new_lines))
    print(f"  ✅ PLAID_ACCESS_TOKEN written to .env")


def write_auth_signal(access_token: str):
    """Write a session signal file so the MCP server can detect auth completion."""
    import json as _json
    AUTH_SIGNAL_FILE.write_text(_json.dumps({
        "authenticated": True,
        "authenticated_at": datetime.utcnow().isoformat() + "Z",
        "user_id": "plaid_user",
    }))
    print(f"  ✅ Auth signal written to {AUTH_SIGNAL_FILE}")


# ─── HTML Pages ───────────────────────────────────────────────────────────────

def _link_page(link_token: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Amex Gold — Connect Your Bank</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      background: #0a0a0a;
      color: #fff;
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .card {{
      background: #1a1a1a;
      border: 1px solid #2a2a2a;
      border-radius: 16px;
      padding: 48px;
      max-width: 480px;
      width: 90%;
      text-align: center;
    }}
    .logo {{
      font-size: 14px;
      font-weight: 600;
      letter-spacing: 3px;
      color: #c9a84c;
      text-transform: uppercase;
      margin-bottom: 32px;
    }}
    h1 {{
      font-size: 28px;
      font-weight: 700;
      margin-bottom: 12px;
      color: #fff;
    }}
    p {{
      color: #888;
      font-size: 15px;
      line-height: 1.6;
      margin-bottom: 32px;
    }}
    .btn {{
      background: #c9a84c;
      color: #000;
      border: none;
      border-radius: 8px;
      padding: 16px 32px;
      font-size: 16px;
      font-weight: 700;
      cursor: pointer;
      width: 100%;
      transition: opacity 0.2s;
    }}
    .btn:hover {{ opacity: 0.9; }}
    .btn:disabled {{ opacity: 0.5; cursor: not-allowed; }}
    .security {{
      margin-top: 24px;
      font-size: 12px;
      color: #555;
    }}
    .security span {{ color: #c9a84c; }}
    .status {{
      margin-top: 20px;
      padding: 12px;
      border-radius: 8px;
      font-size: 14px;
      display: none;
    }}
    .status.success {{ background: #0d2b1a; color: #4ade80; border: 1px solid #166534; }}
    .status.error {{ background: #2b0d0d; color: #f87171; border: 1px solid #991b1b; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="logo">American Express</div>
    <h1>Connect Your Account</h1>
    <p>Securely connect your bank account via Plaid to enable transaction analysis, credit utilization tracking, and personalized Gold card insights.</p>
    <button class="btn" id="connect-btn" onclick="openPlaidLink()">
      🔗 Connect with Plaid
    </button>
    <div class="status" id="status"></div>
    <p class="security">
      <span>Bank-level encryption</span> · Read-only access · No credentials stored
    </p>
  </div>

  <script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
  <script>
    const LINK_TOKEN = "{link_token}";

    function showStatus(msg, type) {{
      const el = document.getElementById('status');
      el.textContent = msg;
      el.className = 'status ' + type;
      el.style.display = 'block';
    }}

    function openPlaidLink() {{
      const btn = document.getElementById('connect-btn');
      btn.disabled = true;
      btn.textContent = 'Opening Plaid...';

      const handler = Plaid.create({{
        token: LINK_TOKEN,
        onSuccess: function(public_token, metadata) {{
          showStatus('✅ Connected! Exchanging token...', 'success');
          // Send public token to our local callback server
          fetch('/exchange', {{
            method: 'POST',
            headers: {{'Content-Type': 'application/json'}},
            body: JSON.stringify({{public_token: public_token, metadata: metadata}})
          }})
          .then(r => r.json())
          .then(data => {{
            if (data.success) {{
              showStatus('✅ Authentication complete! You can close this window and return to Claude.', 'success');
              btn.textContent = '✅ Connected';
            }} else {{
              showStatus('❌ Error: ' + data.error, 'error');
              btn.disabled = false;
              btn.textContent = 'Try Again';
            }}
          }});
        }},
        onExit: function(err, metadata) {{
          btn.disabled = false;
          btn.textContent = '🔗 Connect with Plaid';
          if (err) {{
            showStatus('Connection cancelled: ' + (err.display_message || err.error_message || 'Unknown error'), 'error');
          }}
        }},
        onLoad: function() {{}},
        onEvent: function(eventName, metadata) {{
          console.log('Plaid event:', eventName, metadata);
        }},
      }});

      handler.open();
    }}
  </script>
</body>
</html>"""


def _success_page() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Connected — Amex Gold MCP</title>
  <style>
    body { font-family: -apple-system, sans-serif; background: #0a0a0a; color: #fff;
           min-height: 100vh; display: flex; align-items: center; justify-content: center; }
    .card { background: #1a1a1a; border: 1px solid #166534; border-radius: 16px;
            padding: 48px; max-width: 480px; width: 90%; text-align: center; }
    .icon { font-size: 48px; margin-bottom: 16px; }
    h1 { color: #4ade80; margin-bottom: 12px; }
    p { color: #888; line-height: 1.6; }
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">✅</div>
    <h1>Authentication Complete</h1>
    <p>Your bank account is connected. Return to Claude Desktop to start using your Amex Gold MCP tools.</p>
    <p style="margin-top:16px; font-size:13px; color:#555;">This window can be closed.</p>
  </div>
</body>
</html>"""


def _error_page(msg: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Error — Amex Gold MCP</title>
  <style>
    body {{ font-family: -apple-system, sans-serif; background: #0a0a0a; color: #fff;
           min-height: 100vh; display: flex; align-items: center; justify-content: center; }}
    .card {{ background: #1a1a1a; border: 1px solid #991b1b; border-radius: 16px;
            padding: 48px; max-width: 480px; width: 90%; text-align: center; }}
    h1 {{ color: #f87171; margin-bottom: 12px; }}
    p {{ color: #888; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>❌ Authentication Error</h1>
    <p>{msg}</p>
    <p style="margin-top:16px;"><a href="/" style="color:#c9a84c;">Try again</a></p>
  </div>
</body>
</html>"""


# ─── Flask App ────────────────────────────────────────────────────────────────

try:
    from flask import Flask, request, jsonify, Response
    FLASK_AVAILABLE = True
except ImportError:
    FLASK_AVAILABLE = False

if FLASK_AVAILABLE:
    app = Flask(__name__)
    app.secret_key = os.urandom(24)

    @app.route("/")
    def index():
        """Serve the Plaid Link page."""
        if not PLAID_CLIENT_ID or not PLAID_SECRET:
            return _error_page("PLAID_CLIENT_ID and PLAID_SECRET must be set in .env"), 500
        try:
            link_token = create_link_token()
            _session["link_token"] = link_token
            return Response(_link_page(link_token), mimetype="text/html")
        except Exception as e:
            return _error_page(str(e)), 500

    @app.route("/exchange", methods=["POST"])
    def exchange():
        """Exchange public token for access token."""
        data = request.get_json()
        public_token = data.get("public_token")
        if not public_token:
            return jsonify({"success": False, "error": "No public token provided"}), 400
        try:
            access_token = exchange_public_token(public_token)
            write_access_token(access_token)
            write_auth_signal(access_token)  # Signal file for MCP server to detect
            _session["access_token"] = access_token
            _session["authenticated"] = True
            _session["authenticated_at"] = datetime.utcnow().isoformat()
            print(f"\n  ✅ Plaid OAuth complete — access token saved to .env")
            print(f"  You can now close the browser and use Claude Desktop.\n")
            return jsonify({"success": True})
        except Exception as e:
            _session["error"] = str(e)
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route("/status")
    def status():
        """Check auth status — polled by MCP server."""
        return jsonify({
            "authenticated": _session["authenticated"],
            "has_token": bool(_session.get("access_token")),
            "error": _session.get("error"),
        })

    @app.route("/success")
    def success():
        return Response(_success_page(), mimetype="text/html")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    if not FLASK_AVAILABLE:
        print("❌ Flask not installed. Run: pip install flask")
        sys.exit(1)

    if not PLAID_CLIENT_ID or not PLAID_SECRET:
        print("❌ PLAID_CLIENT_ID and PLAID_SECRET must be set in .env")
        sys.exit(1)

    print(f"\n{'='*60}")
    print("  AMEX GOLD MCP — Plaid OAuth Server")
    print(f"{'='*60}\n")
    print(f"  Environment: {PLAID_ENV}")
    print(f"  Starting server on http://localhost:{CALLBACK_PORT}")
    print(f"\n  Opening browser for Plaid Link authentication...")
    print(f"  Complete the flow in your browser, then return to Claude.\n")

    # Open browser after short delay
    def open_browser():
        import time
        time.sleep(1.5)
        webbrowser.open(f"http://localhost:{CALLBACK_PORT}")

    threading.Thread(target=open_browser, daemon=True).start()

    # Run Flask (suppress werkzeug logs for cleaner output)
    import logging
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)

    app.run(host="localhost", port=CALLBACK_PORT, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
