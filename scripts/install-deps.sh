#!/bin/bash
# Install Python and npm dependencies from their lockfiles.
#
#   install-deps.sh              install everything and enable .githooks
#   install-deps.sh OLD NEW      install only what a lockfile change OLD..NEW needs
#
# The second form is what the post-merge / post-rewrite hooks call after a pull.
set -e
cd "$(git rev-parse --show-toplevel)"

# A pull (OLD set) warns and moves on; a full install is setup, so it fails.
require() {
    command -v "$1" > /dev/null 2>&1 && return 0
    if [ -n "$OLD" ]; then
        echo "install-deps: $1 not found on PATH, skipping its dependencies ($2)." >&2
        return 1
    fi
    echo "install-deps: $1 not found on PATH ($2)." >&2
    exit 1
}

# True when no range was given, or when the range touches any of the paths.
changed() {
    [ -z "$OLD" ] || ! git diff --quiet "$OLD" "$NEW" -- "$@"
}

OLD="$1" NEW="${2:-HEAD}"

# Hooks live in .githooks; a fresh clone doesn't use them until this is set.
[ -n "$OLD" ] || git config core.hooksPath .githooks

if changed uv.lock pyproject.toml && require uv "brew install uv, or see https://docs.astral.sh/uv/"; then
    echo "Syncing Python dependencies (uv)..."
    uv sync --locked --extra dev --quiet
fi

for dir in . frontend; do
    if [ -f "$dir/package-lock.json" ] && changed "$dir/package-lock.json" \
        && require npm "install Node from frontend/.nvmrc"; then
        echo "Installing npm dependencies in ${dir/#./the repo root}..."
        (cd "$dir" && npm ci --no-audit --no-fund --loglevel=error)
    fi
done
