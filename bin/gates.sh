#!/usr/bin/env bash
set -euo pipefail

factory=$(cd "$(dirname "$0")/.." && pwd)
cd "$(git rev-parse --show-toplevel)"
python3 "$factory/bin/factory_check.py"
python3 "$factory/bin/history.py" check HEAD
git diff --no-color --ignore-submodules -U10 --src-prefix=a/ --dst-prefix=b/ "$(git hash-object -t tree /dev/null)" |
    python3 "$factory/bin/comments_guard.py"
python3 "$factory/bin/constitution_check.py" .specify/memory/constitution.md
