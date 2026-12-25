#!/bin/bash
# Run the same static checks as CI: ruff, format, mypy, docs, constraints.
set -e
cd "$(dirname "$0")/.."

echo "=== Ruff ==="
ruff check codimension cdmplugins
echo "Ruff OK"

echo ""
echo "=== Ruff format ==="
ruff format --check codimension cdmplugins
echo "Ruff format OK"

echo ""
echo "=== Mypy ==="
# Exclude flowui/everything.py - demo file with intentional patterns
python -m mypy $(find codimension cdmplugins -name '*.py' ! -path '*/flowui/everything.py')
echo "Mypy OK"

echo ""
echo "=== Docs ==="
python scripts/check_docs.py
python scripts/check_constraints.py
echo "Docs OK"
