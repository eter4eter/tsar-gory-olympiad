#!/usr/bin/env bash
# Поднимает олимпиаду с нуля на новом Mac: инструменты, Python 3.9, зависимости,
# каталоги, демо-контент и запуск сервера.
set -euo pipefail

cd "$(dirname "$0")/.."
unset VIRTUAL_ENV || true

PORT="${PORT:-8000}"
START=1
SEED=1

usage() {
  cat <<'EOF'
Использование: ./scripts/setup.sh [--no-start] [--no-seed] [--port N]

  --no-start   подготовить окружение и не запускать сервер
  --no-seed    не добавлять демо-олимпиаду
  --port N     порт сервера (по умолчанию 8000 или $PORT)

Скрипт ставит Command Line Tools, Homebrew, uv и Python 3.9, если их нет.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --no-start) START=0 ;;
    --no-seed) SEED=0 ;;
    --port)
      [ $# -ge 2 ] || { echo "Ошибка: --port требует значение" >&2; exit 2; }
      PORT="$2"
      shift
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Неизвестный аргумент: $1" >&2; usage; exit 2 ;;
  esac
  shift
done

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\nОшибка: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Darwin" ] || die "скрипт рассчитан на macOS"

say "Проверяю Command Line Tools"
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install >/dev/null 2>&1 || true
  die "дождитесь установки Command Line Tools и запустите скрипт снова"
fi

if ! command -v brew >/dev/null 2>&1; then
  say "Ставлю Homebrew — потребуется пароль администратора"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  if [ -x /opt/homebrew/bin/brew ]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  elif [ -x /usr/local/bin/brew ]; then
    eval "$(/usr/local/bin/brew shellenv)"
  fi
fi
command -v brew >/dev/null 2>&1 || die "Homebrew не установился — добавьте brew в PATH"

if ! command -v uv >/dev/null 2>&1; then
  say "Ставлю uv"
  if ! brew install uv; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi
command -v uv >/dev/null 2>&1 || die "uv не установился"

py_version() { "$1" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null || true; }

find_py39() {
  for candidate in /usr/bin/python3 python3.9 python3; do
    command -v "$candidate" >/dev/null 2>&1 || continue
    case "$(py_version "$candidate")" in
      3.9.*) printf '%s\n' "$candidate"; return 0 ;;
    esac
  done
  return 1
}

PY="$(find_py39 || true)"
if [ -z "$PY" ]; then
  say "Python 3.9 не найден — ставлю python@3.9"
  if brew install python@3.9; then
    PY="$(find_py39 || true)"
    if [ -z "$PY" ]; then
      PY="$(brew --prefix python@3.9)/bin/python3.9"
    fi
  else
    say "Формула python@3.9 недоступна — ставлю 3.9 через uv"
    uv python install 3.9
    PY="$(uv python find 3.9)"
  fi
fi
[ -n "$PY" ] || die "не удалось найти Python 3.9"
say "Python: $("$PY" --version 2>&1)"

export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
say "Создаю виртуальное окружение .venv и ставлю в него зависимости"
uv sync --locked --python "$PY"

[ -x .venv/bin/python ] || die "виртуальное окружение .venv не создалось"
VENV_REAL="$(cd .venv && pwd -P)"
PREFIX="$(.venv/bin/python -c 'import sys; print(sys.prefix)')"
[ "$PREFIX" = "$VENV_REAL" ] || die "uv использовал не .venv, а $PREFIX"
.venv/bin/python -c "import fastapi, uvicorn, jinja2" \
  || die "зависимости не установились в .venv"
say "Зависимости в $VENV_REAL — системный Python не затрагивается"

mkdir -p data media

if [ "$SEED" = 1 ]; then
  say "Заполняю демо-контентом, если база пуста"
  uv run python -m scripts.seed_demo --db "${OLYMPIAD_DB:-data/olympiad.sqlite3}"
fi

IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
printf '\nГотово.\n'
printf '  Пульт:    http://127.0.0.1:%s/master  (PIN %s)\n' "$PORT" "${OLYMPIAD_PIN:-2468}"
printf '  Проектор: http://%s:%s/screen\n' "${IP:-<ip-ведущего>}" "$PORT"
printf '  Команды:  http://%s:%s/team\n' "${IP:-<ip-ведущего>}" "$PORT"

if [ "$START" = 1 ]; then
  say "Запускаю сервер, Ctrl+C — остановить"
  exec env PORT="$PORT" ./scripts/run.sh
fi

printf '\nЗапуск: ./scripts/run.sh\n'
printf 'Активация окружения (необязательно): source .venv/bin/activate\n'
