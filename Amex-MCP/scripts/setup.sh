#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Amex Gold MCP Server — Setup Script
# Run this once to install dependencies and configure the server.
# ─────────────────────────────────────────────────────────────────────────────

set -e

echo ""
echo "============================================================"
echo "  AMEX GOLD MCP SERVER — Setup"
echo "============================================================"
echo ""

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
echo "Python version: $PYTHON_VERSION"

# Create virtual environment
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
    echo "  ✅ Virtual environment created"
else
    echo "  ✅ Virtual environment already exists"
fi

# Activate venv
source venv/bin/activate

# Install dependencies
echo ""
echo "Installing dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo "  ✅ Dependencies installed"

# Create .env if it doesn't exist
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo ""
    echo "  ✅ Created .env from .env.example"
    echo "  ⚠️  Edit .env and add your API keys before running the server"
else
    echo "  ✅ .env already exists"
fi

# Generate a random MCP API key if not set
if grep -q "your-strong-random-api-key-here" .env; then
    API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
    sed -i '' "s/your-strong-random-api-key-here/$API_KEY/" .env
    echo ""
    echo "  ✅ Generated MCP_API_KEY: $API_KEY"
    echo "     (saved to .env)"
fi

echo ""
echo "============================================================"
echo "  NEXT STEPS"
echo "============================================================"
echo ""
echo "1. Edit .env and add your credentials:"
echo "   - PLAID_CLIENT_ID and PLAID_SECRET (from dashboard.plaid.com)"
echo "   - GOOGLE_PLACES_API_KEY (from console.cloud.google.com)"
echo ""
echo "2. (Optional) Connect Plaid sandbox:"
echo "   source venv/bin/activate"
echo "   python scripts/plaid_setup.py"
echo ""
echo "3. Add to Claude Desktop config:"
echo "   See claude_desktop_config.json in this directory"
echo ""
echo "4. Test the server:"
echo "   source venv/bin/activate"
echo "   python server.py"
echo ""
echo "  ✅ Setup complete!"
echo ""
