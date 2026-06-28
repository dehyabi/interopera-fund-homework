#!/bin/bash
# Run script for Interopera Fund Compliance Reporting System
# Usage: ./run.sh [firm_a|firm_b|both|test]

set -e

FIRM="${1:-both}"
PYTHON="python3"

echo "========================================"
echo "Meridian Fixed Income Fund — Compliance Reporting System"
echo "========================================"

if [ "$FIRM" = "firm_a" ] || [ "$FIRM" = "both" ]; then
    echo ""
    echo "--- Running Firm A ---"
    $PYTHON src/main.py --config config/firm_A_config.yaml --output output/firm_a --verbose
fi

if [ "$FIRM" = "firm_b" ] || [ "$FIRM" = "both" ]; then
    echo ""
    echo "--- Running Firm B ---"
    $PYTHON src/main.py --config config/firm_B_config.yaml --output output/firm_b --verbose
fi

if [ "$FIRM" = "test" ]; then
    echo ""
    echo "--- Running Test Suite ---"
    $PYTHON src/test_system.py
fi

echo ""
echo "========================================"
echo "Done! Check output/ directory for results."
echo "========================================"
