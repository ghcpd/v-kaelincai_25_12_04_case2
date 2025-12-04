#!/bin/bash
# Setup script for Weather Forecast v2
# Installs dependencies and prepares environment

set -e

echo "========================================"
echo "Weather Forecast v2 - Setup Script"
echo "========================================"

# Check Python version
echo "[*] Checking Python version..."
python_version=$(python --version 2>&1 | awk '{print $2}')
echo "[✓] Python $python_version detected"

# Install dependencies
echo "[*] Installing dependencies..."
pip install -r requirements.txt -q
echo "[✓] Dependencies installed"

# Create necessary directories
echo "[*] Creating log directories..."
mkdir -p logs results
echo "[✓] Directories created"

echo ""
echo "========================================"
echo "Setup Complete!"
echo "========================================"
echo ""
echo "Next steps:"
echo "  1. Run tests: pytest tests/ -v"
echo "  2. Run integration tests: python -m pytest tests/test_integration_v2.py -v"
echo "  3. Start API server: python -m src.api_v2"
echo ""
