#!/usr/bin/env sh
set -eu
git diff --check
git branch --show-current | grep -E '^agent/' >/dev/null || { echo 'Refusing staging deploy outside agent/* branch' >&2; exit 2; }
python -m pytest
echo 'Checks passed. Connect an approved staging deploy command in your environment.'
