#!/usr/bin/env bash
# scripts/resume_check.sh — проверка состояния перед продолжением работы (P0.1)
#
# Показывает:
#   - git status (закоммичено ли всё)
#   - git log -1 (последний коммит)
#   - непушнутые коммиты (git log origin/main..HEAD)
#   - незавершённое из docs/PROGRESS.md (записи без «Заблокировано: нет» / без коммита)
#
# Используется в начале каждого сеанса (см. G1, G6) и при продолжении в новом аккаунте.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_PROGRESS_DIR:-$REPO_ROOT}"

echo "===== resume_check: $(date) ====="
echo "repository: $REPO_ROOT"
echo "branch: $(git branch --show-current 2>/dev/null || echo unknown)"

echo
echo "----- git status -----"
git status --short

echo
echo "----- git log -1 -----"
git log -1 --oneline 2>/dev/null || echo "(no commits)"

echo
echo "----- непушнутые коммиты (origin/main..HEAD) -----"
if git rev-parse --verify origin/main >/dev/null 2>&1; then
  UNPUSHED="$(git log origin/main..HEAD --oneline 2>/dev/null || true)"
  if [ -z "$UNPUSHED" ]; then
    echo "(все коммиты запушены в origin/main)"
  else
    echo "$UNPUSHED"
  fi
else
  echo "origin/main не найден — выполните git fetch origin"
fi

echo
echo "----- незавершённое из docs/PROGRESS.md -----"
PROGRESS="docs/PROGRESS.md"
if [ -f "$PROGRESS" ]; then
  # Находим первую (самую свежую) запись и проверяет, есть ли у неё раздел «Заблокировано».
  awk '
    /^## / { in_block=1; print; next }
    in_block && /^### Заблокировано/ { print; in_block=0; next }
    in_block { print }
  ' "$PROGRESS" | head -40
else
  echo "docs/PROGRESS.md не найден — создайте его (см. P0.1)"
fi

echo
echo "===== resume_check done ====="
