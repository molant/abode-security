#!/bin/bash
# Development environment setup for a fresh clone. Worktrees made with
# `wt new` and pulls run scripts/install-deps.sh on their own.
set -e

"$(dirname "$0")/install-deps.sh"

echo "✅ Development environment setup complete!"
echo ""
echo "You can now:"
echo "  - Run tests:           uv run pytest"
echo "  - Run linting:         uv run ruff check ."
echo "  - Run type checking:   uv run mypy custom_components/abode_security"
echo "  - Run full local CI:   ./scripts/check.sh"
echo "  - Start dev env:       ./scripts/dev.sh"
