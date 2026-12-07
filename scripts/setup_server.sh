#!/bin/bash
#
# Scrawl Server Setup Script
# Run this on your Linux server to set up daily note syncing.
#
# Prerequisites:
#   - Git installed
#   - Internet access (for uv, Python, and pip packages)
#
# Before running:
#   1. Copy credentials.json and token.json from your laptop to the server
#   2. Update the variables below with your actual values
#
set -euo pipefail

# ---- CONFIGURE THESE ----
INSTALL_DIR="$HOME/scrawl"
ANTHROPIC_API_KEY="your-anthropic-api-key"
NEON_DATABASE_URL="your-neon-database-url"
GOODNOTES_FOLDER_NAME="GoodNotes"
GOODNOTES_SUBFOLDER_IDS="1aqYuqFRdCC0BXp1zfGDiinK2u7Rn_DkH"
CRON_HOUR="19"  # 7 PM, server local time
CRON_MINUTE="0"
CRON_DAYS="1-5"  # Monday-Friday
# --------------------------

echo "=== Scrawl Server Setup ==="

# Install uv if not present
if ! command -v uv &> /dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi

# Clone if not present
if [ ! -d "$INSTALL_DIR" ]; then
    echo "Cloning scrawl..."
    git clone https://github.com/tycop3land/scrawl.git "$INSTALL_DIR"
fi

cd "$INSTALL_DIR"

# Create .env
echo "Writing .env..."
cat > .env << EOF
ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
NEON_DATABASE_URL=${NEON_DATABASE_URL}
GOOGLE_CREDENTIALS_PATH=./credentials.json
GOOGLE_TOKEN_PATH=./token.json
GOODNOTES_FOLDER_NAME=${GOODNOTES_FOLDER_NAME}
GOODNOTES_SUBFOLDER_IDS=${GOODNOTES_SUBFOLDER_IDS}
EOF

# Check for Google credentials
if [ ! -f "credentials.json" ]; then
    echo ""
    echo "WARNING: credentials.json not found!"
    echo "Copy it from your laptop:"
    echo "  scp ~/projects/scrawl/credentials.json <user>@<your-server>:${INSTALL_DIR}/"
fi

if [ ! -f "token.json" ]; then
    echo ""
    echo "WARNING: token.json not found!"
    echo "Copy it from your laptop:"
    echo "  scp ~/projects/scrawl/token.json <user>@<your-server>:${INSTALL_DIR}/"
fi

# Install dependencies
echo "Installing dependencies..."
uv sync

# Test the connection
echo "Testing database connection..."
uv run python -c "from scrawl.db import get_connection; c = get_connection(); print('DB connected'); c.close()"

# Set up cron job
CRON_CMD="cd ${INSTALL_DIR} && ${HOME}/.local/bin/uv run python scripts/cron_sync.py >> ${INSTALL_DIR}/logs/sync.log 2>&1"
CRON_LINE="${CRON_MINUTE} ${CRON_HOUR} * * ${CRON_DAYS} ${CRON_CMD}"

mkdir -p "${INSTALL_DIR}/logs"

# Add to crontab (avoid duplicates)
(crontab -l 2>/dev/null | grep -v "cron_sync.py"; echo "$CRON_LINE") | crontab -

# Set up MCP server as a systemd service
echo "Setting up MCP server service..."
SERVICE_FILE="/etc/systemd/system/scrawl-mcp.service"
sudo cp "${INSTALL_DIR}/scripts/scrawl-mcp.service" "$SERVICE_FILE"
sudo sed -i "s|/home/ty/scrawl|${INSTALL_DIR}|g" "$SERVICE_FILE"
sudo sed -i "s|User=ty|User=$(whoami)|g" "$SERVICE_FILE"
sudo sed -i "s|/home/ty/.local/bin/uv|$(which uv)|g" "$SERVICE_FILE"
sudo systemctl daemon-reload
sudo systemctl enable scrawl-mcp
sudo systemctl start scrawl-mcp

echo ""
echo "=== Setup Complete ==="
echo ""
echo "Cron job scheduled: weekdays at ${CRON_HOUR}:$(printf '%02d' ${CRON_MINUTE})"
echo "MCP server running on port 8100"
echo "Logs: ${INSTALL_DIR}/logs/sync.log"
echo ""
echo "To test sync now:"
echo "  cd ${INSTALL_DIR} && uv run python scripts/cron_sync.py"
echo ""
echo "To check services:"
echo "  crontab -l"
echo "  sudo systemctl status scrawl-mcp"
echo ""
echo "Work laptop MCP config (add via claude mcp add or ~/.claude.json):"
echo "  URL: http://$(hostname -I | awk '{print $1}'):8100/mcp"
