#!/usr/bin/env bash
# ============================================================================
#  TraceLens - Authorized OSINT & Digital Exposure Intelligence Platform
#  Installer for Kali Linux / Debian-based distributions
#
#  Install modes (automatic):
#    * run as a normal user        -> per-user install under ~/.tracelens
#                                     menu entry in ~/.local/share/applications
#    * run with sudo / as root     -> system-wide install under /opt/tracelens
#                                     menu entry in /usr/share/applications
#                                     (owned by the invoking user, so the app
#                                      can write its database and logs)
#
#  After installation launch TraceLens like any other application:
#    Applications menu  ->  TraceLens
#    or run:  tracelens        (also opens the UI in your browser)
#
#  Uninstall:  bash uninstall.sh   (next to this file; --purge removes data)
# ============================================================================
if [ -z "${BASH_VERSION:-}" ]; then exec bash "$0" "$@"; fi
set -euo pipefail

APP_NAME="TraceLens"
APP_VERSION="1.0.0"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BOLD="\033[1m"; CYAN="\033[36m"; GREEN="\033[32m"; YELLOW="\033[33m"; RED="\033[31m"; RESET="\033[0m"
step() { echo -e "${CYAN}[*]${RESET} $1"; }
ok()   { echo -e "${GREEN}[+]${RESET} $1"; }
warn() { echo -e "${YELLOW}[!]${RESET} $1"; }
fail() { echo -e "${RED}[x]${RESET} $1"; exit 1; }

# ----------------------------------------------------------------------------
# 0. install mode: per-user vs system-wide
# ----------------------------------------------------------------------------
if [ "$(id -u)" -eq 0 ]; then
  SYSTEM_INSTALL=1
  OWNER_USER="${SUDO_USER:-root}"
  OWNER_GROUP="$(id -gn "$OWNER_USER" 2>/dev/null || echo "$OWNER_USER")"
  INSTALL_DIR="${TRACLENS_INSTALL_DIR:-/opt/tracelens}"
  BIN_DIR="$INSTALL_DIR/bin"
  LAUNCHER_DIR="/usr/local/bin"
  DESKTOP_DIR="/usr/share/applications"
  ICON_ROOT="/usr/share/icons/hicolor"
  # also drop the entry into the invoking user's applications dir so the menu
  # shows it immediately even before the system menu database is refreshed
  SUDO_USER_HOME="$(getent passwd "$OWNER_USER" 2>/dev/null | cut -d: -f6)"
  USER_DESKTOP_DIR="${SUDO_USER_HOME:+$SUDO_USER_HOME/.local/share/applications}"
else
  SYSTEM_INSTALL=0
  OWNER_USER=""
  INSTALL_DIR="${TRACLENS_INSTALL_DIR:-$HOME/.tracelens}"
  BIN_DIR="$INSTALL_DIR/bin"
  LAUNCHER_DIR="$HOME/.local/bin"
  DESKTOP_DIR="$HOME/.local/share/applications"
  ICON_ROOT="$HOME/.local/share/icons/hicolor"
  USER_DESKTOP_DIR=""
fi
APP_DIR="$INSTALL_DIR/app"
VENV_DIR="$INSTALL_DIR/venv"
LOG_DIR="$INSTALL_DIR/logs"
DATA_DIR="$INSTALL_DIR/data"
LOCAL_BIN="$LAUNCHER_DIR"
PORT="${TRACLENS_PORT:-8765}"

if [ "$SYSTEM_INSTALL" -eq 1 ] && [ -z "${SUDO_USER:-}" ]; then
  warn "Running as root without sudo: files will be owned by root."
  warn "Launch from the applications menu or run:  /usr/local/bin/tracelens"
fi

echo ""
echo -e "${BOLD}${CYAN}  TraceLens $APP_VERSION installer  ${RESET}"
echo -e "  Discover. Correlate. Assess. Remediate."
if [ "$SYSTEM_INSTALL" -eq 1 ]; then
  echo -e "  Mode: ${BOLD}system-wide${RESET}  (install dir: $INSTALL_DIR)"
else
  echo -e "  Mode: ${BOLD}per-user${RESET}      (install dir: $INSTALL_DIR)"
fi
echo ""

# ----------------------------------------------------------------------------
# 1. prerequisites
# ----------------------------------------------------------------------------
step "Checking prerequisites..."
command -v python3 >/dev/null 2>&1 || fail "python3 is required (sudo apt install python3)."
PYV=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || fail "Python 3.10+ required, found $PYV."
ok "python3 $PYV"

if ! python3 -m venv --help >/dev/null 2>&1; then
  fail "python3 venv module missing. Run:  sudo apt install -y python3-venv  ...then re-run this installer."
fi
ok "python3 venv available"

command -v curl >/dev/null 2>&1 || echo -e "    (curl not found - the launcher will fall back to wget/python, no problem.)"

[ -d "$SRC_DIR/backend" ] || fail "backend/ folder not found next to install.sh (extract the zip first, then run ./install.sh from inside it)."

# ----------------------------------------------------------------------------
# 2. stop any previously running TraceLens server (old code must not survive)
# ----------------------------------------------------------------------------
step "Stopping any previously running TraceLens server..."
pkill -f "uvicorn app.main:app --host 127.0.0.1" >/dev/null 2>&1 || true
rm -f "$INSTALL_DIR/tracelens.pid" "$INSTALL_DIR/runtime.port" 2>/dev/null || true
sleep 1
ok "done"

# ----------------------------------------------------------------------------
# 3. layout
# ----------------------------------------------------------------------------
step "Creating directories under $INSTALL_DIR ..."
mkdir -p "$APP_DIR" "$BIN_DIR" "$LOG_DIR" "$DATA_DIR/reports" "$LOCAL_BIN" "$DESKTOP_DIR" \
         "$ICON_ROOT/512x512/apps" "$ICON_ROOT/64x64/apps"
ok "done"

# ----------------------------------------------------------------------------
# 3. application files (re-run safe: replace, never nest)
# ----------------------------------------------------------------------------
step "Copying application files..."
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/data/reports"
cp -r "$SRC_DIR/backend/." "$APP_DIR/"
rm -rf "$APP_DIR/data"
rm -rf "$INSTALL_DIR/scripts"
cp -r "$SRC_DIR/scripts" "$INSTALL_DIR/scripts"

if [ -d "$SRC_DIR/frontend/dist" ]; then
  mkdir -p "$APP_DIR/frontend"
  rm -rf "$APP_DIR/frontend/dist"
  cp -r "$SRC_DIR/frontend/dist" "$APP_DIR/frontend/dist"
  [ -f "$APP_DIR/frontend/dist/index.html" ] || fail "frontend bundle is incomplete (index.html missing)."
  ok "pre-built frontend bundle installed (no Node.js needed)"
elif [ -d "$SRC_DIR/frontend" ] && command -v npm >/dev/null 2>&1; then
  step "No dist/ bundle found; building frontend with npm (one-time)..."
  (cd "$SRC_DIR/frontend" && npm install --no-audit --no-fund && npm run build)
  mkdir -p "$APP_DIR/frontend"
  rm -rf "$APP_DIR/frontend/dist"
  cp -r "$SRC_DIR/frontend/dist" "$APP_DIR/frontend/dist"
  ok "frontend built from source"
else
  fail "frontend/dist missing and npm unavailable. Install Node.js (sudo apt install -y nodejs npm) and re-run."
fi

# ----------------------------------------------------------------------------
# 4. python environment
# ----------------------------------------------------------------------------
if [ -x "$VENV_DIR/bin/pip" ]; then
  step "Reusing existing virtualenv..."
else
  step "Creating Python virtual environment..."
  rm -rf "$VENV_DIR"
  python3 -m venv "$VENV_DIR" || fail "could not create the virtualenv (is python3-venv installed?)."
fi
PIP="$VENV_DIR/bin/pip"
"$PIP" install --quiet --upgrade pip 2>/dev/null || warn "pip self-upgrade skipped (offline?)."
step "Installing backend dependencies (this takes a couple of minutes)..."
"$PIP" install --quiet -r "$APP_DIR/requirements.txt" \
  || fail "dependency installation failed - check your internet connection and re-run this installer."
ok "dependencies installed"

# ----------------------------------------------------------------------------
# 5. secrets + configuration
# ----------------------------------------------------------------------------
ENV_FILE="$INSTALL_DIR/.env"
if [ -f "$ENV_FILE" ]; then
  warn "existing configuration kept: $ENV_FILE"
else
  step "Generating secrets and configuration..."
  SECRET_KEY=$("$VENV_DIR/bin/python" -c 'import secrets; print(secrets.token_urlsafe(48))')
  ADMIN_PASSWORD=$("$VENV_DIR/bin/python" -c 'import secrets; print(secrets.token_urlsafe(9))')
  cat > "$ENV_FILE" <<EOF
# TraceLens configuration (generated by install.sh)
TRACLENS_ENVIRONMENT=production
TRACLENS_SECRET_KEY=$SECRET_KEY
TRACLENS_DATABASE_URL=sqlite:///$DATA_DIR/tracelens.db
TRACLENS_DATA_DIR=$DATA_DIR
TRACLENS_REPORTS_DIR=$DATA_DIR/reports
TRACLENS_BOOTSTRAP_ADMIN_EMAIL=admin@tracelens.local
TRACLENS_BOOTSTRAP_ADMIN_PASSWORD=$ADMIN_PASSWORD
TRACLENS_CORS_ORIGINS=http://127.0.0.1:$PORT,http://localhost:$PORT
TRACLENS_RATE_LIMIT_PER_MINUTE=120
TRACLENS_DEMO_MODE=true
TRACLENS_PORT=$PORT
# Optional integration keys (configure in the app under Integrations instead):
# TRACLENS_HIBP_API_KEY=
# TRACLENS_GITHUB_TOKEN=
EOF
  chmod 600 "$ENV_FILE"
  ADMIN_PASSWORD_SHOWN="$ADMIN_PASSWORD"
  ok "secrets generated"
fi

# chosen port persisted for the launcher
grep -q "^TRACLENS_PORT=" "$ENV_FILE" || echo "TRACLENS_PORT=$PORT" >> "$ENV_FILE"

# ----------------------------------------------------------------------------
# 6. database migrations + demo workspace
# ----------------------------------------------------------------------------
step "Applying database migrations..."
(cd "$APP_DIR" && "$VENV_DIR/bin/python" -m alembic upgrade head) \
  || warn "alembic upgrade reported an issue; tables will also be created on first start."
ok "database ready at $DATA_DIR/tracelens.db"

step "Seeding clearly-labeled demonstration workspace (idempotent)..."
(cd "$APP_DIR" && TRACLENS_DEMO_MODE=true "$VENV_DIR/bin/python" "$INSTALL_DIR/scripts/seed_demo.py") \
  || warn "demo seed skipped (it also runs automatically on first start)."

# ----------------------------------------------------------------------------
# 7. launcher scripts
# ----------------------------------------------------------------------------
step "Installing launcher scripts..."
cat > "$BIN_DIR/tracelens" <<'LAUNCHER_EOF'
#!/usr/bin/env bash
# TraceLens launcher: starts the local server if needed, then opens the UI.
set -u
INSTALL_DIR="__INSTALL_DIR__"
APP_DIR="$INSTALL_DIR/app"
VENV_PY="$INSTALL_DIR/venv/bin/python"
ENV_FILE="$INSTALL_DIR/.env"
PIDFILE="$INSTALL_DIR/tracelens.pid"
LOGFILE="$INSTALL_DIR/logs/tracelens.log"
RUNTIME_PORT_FILE="$INSTALL_DIR/runtime.port"
GREEN="\033[32m"; RED="\033[31m"; RESET="\033[0m"

mkdir -p "$INSTALL_DIR/logs" 2>/dev/null || true

env_var() { grep -E "^$1=" "$ENV_FILE" 2>/dev/null | tail -n 1 | cut -d= -f2-; }
have()    { command -v "$1" >/dev/null 2>&1; }

DEFAULT_PORT="$(env_var TRACLENS_PORT)"; DEFAULT_PORT="${DEFAULT_PORT:-8765}"
APP_VERSION="__APP_VERSION__"

health_on() {  # $1 = port; bundled python -> curl -> wget (single attempt, no retries)
  if [ -x "$VENV_PY" ]; then
    "$VENV_PY" -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:$1/health',timeout=2)" >/dev/null 2>&1 && return 0
  fi
  if have curl; then curl -sf -m 2 "http://127.0.0.1:$1/health" >/dev/null 2>&1 && return 0; fi
  if have wget; then wget -q -T 2 -t 1 --tries=1 -O /dev/null "http://127.0.0.1:$1/health" >/dev/null 2>&1 && return 0; fi
  return 1
}

port_free() {  # $1 = port
  [ -x "$VENV_PY" ] || return 0
  "$VENV_PY" -c "
import socket, sys
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    s.bind(('127.0.0.1', int(sys.argv[1])))
    sys.exit(0)
except OSError:
    sys.exit(1)
finally:
    s.close()
" "$1" >/dev/null 2>&1
}

server_version() {  # $1 = port -> prints the /health version or nothing
  if [ -x "$VENV_PY" ]; then
    "$VENV_PY" -c "
import json, urllib.request
try:
    with urllib.request.urlopen('http://127.0.0.1:$1/health', timeout=2) as r:
        print(json.load(r).get('version', ''))
except Exception:
    pass
" 2>/dev/null
    return 0
  fi
  if have curl; then curl -sf -m 2 "http://127.0.0.1:$1/health" 2>/dev/null; fi
}

open_browser() {  # $1 = url - prefer a dedicated app window over a browser tab
  local url="$1"
  if [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then
    echo "No graphical session detected (SSH/headless). Open: $url"
    return 0
  fi
  # A dedicated profile under the user's cache dir: writable in every install
  # mode (also inside snap-confined chromium) and lets the app window start
  # independently of the user's normal browser session.
  local profile="$HOME/.cache/tracelens-browser"
  mkdir -p "$profile" 2>/dev/null || true
  local b pid
  # 1) Chromium-family: standalone application window (no tabs, no URL bar).
  #    Verify the process survived startup; a broken/flag-unsupported browser
  #    exits immediately, then we simply try the next option.
  for b in chromium chromium-browser google-chrome-stable google-chrome chrome brave-browser microsoft-edge; do
    if have "$b"; then
      nohup "$b" --app="$url" --class=TraceLens --name=TraceLens \
        --user-data-dir="$profile" \
        --no-first-run --no-default-browser-check --disable-session-crashed-bubble \
        --password-store=basic >/dev/null 2>&1 &
      pid=$!
      sleep 1.5
      if kill -0 "$pid" 2>/dev/null; then return 0; fi
      echo "  ($b did not start - trying the next option...)"
    fi
  done
  # 2) Firefox: separate window of its own (not a tab of an existing window).
  for b in firefox firefox-esr; do
    if have "$b"; then
      nohup "$b" --new-window "$url" >/dev/null 2>&1 &
      pid=$!
      sleep 1.5
      if kill -0 "$pid" 2>/dev/null; then return 0; fi
      echo "  ($b did not start - trying the next option...)"
    fi
  done
  # 3) Generic fallbacks (fire-and-forget: these delegate and exit quickly).
  if have xdg-open; then nohup xdg-open "$url" >/dev/null 2>&1 & return 0; fi
  if have gio; then nohup gio open "$url" >/dev/null 2>&1 & return 0; fi
  if have sensible-browser; then nohup sensible-browser "$url" >/dev/null 2>&1 & return 0; fi
  if have notify-send; then nohup notify-send "TraceLens" "TraceLens is running at $url" >/dev/null 2>&1 & fi
  echo ""
  echo "Could not open a browser window automatically."
  echo "Copy this address into any browser:  $url"
}

# Find an already-running TraceLens server (this or any install) whose version
# matches the installed app. A server from an OLDER version must be replaced.
find_running() {
  local p rp
  rp="$(cat "$RUNTIME_PORT_FILE" 2>/dev/null || true)"
  for p in "$DEFAULT_PORT" "$rp" $(seq 8765 8785); do
    [ -n "$p" ] || continue
    health_on "$p" || continue
    if [ "$(server_version "$p")" = "$APP_VERSION" ]; then
      echo "$p"
      return 0
    fi
  done
  return 1
}

PORT="$(find_running || true)"
if [ -n "$PORT" ]; then
  echo "TraceLens is already running."
else
  # No matching server: stop stale/broken leftovers of any previous version,
  # then start the freshly installed one.
  if [ -f "$PIDFILE" ]; then
    OLD_PID="$(cat "$PIDFILE" 2>/dev/null || true)"
    [ -n "${OLD_PID:-}" ] && kill "$OLD_PID" 2>/dev/null || true
    rm -f "$PIDFILE"
  fi
  pkill -f "uvicorn app.main:app --host 127.0.0.1" 2>/dev/null || true
  sleep 1
  rm -f "$RUNTIME_PORT_FILE"
  if [ ! -x "$VENV_PY" ]; then
    echo "TraceLens is not installed at $INSTALL_DIR - run install.sh first." >&2
    exit 1
  fi
  PORT="$DEFAULT_PORT"
  if ! port_free "$PORT"; then
    echo "Port $PORT is busy; looking for a free port..."
    for CAND in $(seq 8766 8785); do
      if port_free "$CAND"; then PORT="$CAND"; break; fi
    done
  fi
  echo "Starting TraceLens server on http://127.0.0.1:$PORT ..."
  cd "$APP_DIR" || exit 1
  : > "$LOGFILE" 2>/dev/null || true
  nohup "$VENV_PY" -B -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >> "$LOGFILE" 2>&1 &
  SERVER_PID=$!
  echo "$SERVER_PID" > "$PIDFILE" 2>/dev/null || true
  READY=0
  for _ in $(seq 1 90); do
    if health_on "$PORT"; then READY=1; break; fi
    kill -0 "$SERVER_PID" 2>/dev/null || break
    sleep 0.5
  done
  if [ "$READY" -ne 1 ]; then
    echo "Server failed to start - last log lines:" >&2
    tail -n 15 "$LOGFILE" >&2 2>/dev/null || true
    exit 1
  fi
  printf '%s' "$PORT" > "$RUNTIME_PORT_FILE" 2>/dev/null || true
fi

echo "TraceLens ready: http://127.0.0.1:$PORT"
open_browser "http://127.0.0.1:$PORT"
LAUNCHER_EOF
sed -i "s|__INSTALL_DIR__|$INSTALL_DIR|g; s|__APP_VERSION__|$APP_VERSION|g" "$BIN_DIR/tracelens"
chmod 755 "$BIN_DIR/tracelens"

cat > "$BIN_DIR/tracelens-stop" <<'STOP_EOF'
#!/usr/bin/env bash
# TraceLens: stop the background server.
set -u
PIDFILE="__INSTALL_DIR__/tracelens.pid"
stopped=0
if [ -f "$PIDFILE" ]; then
  PID="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
    kill "$PID" 2>/dev/null && stopped=1
  fi
  rm -f "$PIDFILE"
fi
if [ "$stopped" -eq 0 ]; then
  if pkill -f "uvicorn app.main:app --host 127.0.0.1" 2>/dev/null; then stopped=1; fi
fi
if [ "$stopped" -eq 1 ]; then
  echo "TraceLens stopped."
else
  echo "TraceLens is not running."
fi
STOP_EOF
sed -i "s|__INSTALL_DIR__|$INSTALL_DIR|g" "$BIN_DIR/tracelens-stop"
chmod 755 "$BIN_DIR/tracelens-stop"

# command-line entry points on PATH
rm -f "$LOCAL_BIN/tracelens" "$LOCAL_BIN/tracelens-stop"
ln -sf "$BIN_DIR/tracelens" "$LOCAL_BIN/tracelens"
ln -sf "$BIN_DIR/tracelens-stop" "$LOCAL_BIN/tracelens-stop"
ok "launchers installed ($LOCAL_BIN/tracelens, $LOCAL_BIN/tracelens-stop)"

# make sure ~/.local/bin is on PATH for future shells (per-user installs)
if [ "$SYSTEM_INSTALL" -eq 0 ]; then
  case ":$PATH:" in
    *":$LOCAL_BIN:"*) : ;;
    *)
      for RC in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.profile"; do
        [ -f "$RC" ] || continue
        if ! grep -qs "\.local/bin" "$RC"; then
          printf '\n# Added by TraceLens installer\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$RC"
          break
        fi
      done
      ;;
  esac
  warn "If 'tracelens' is not found in THIS terminal, run:  source ~/.bashrc   (or open a new terminal)"
fi

# ----------------------------------------------------------------------------
# 8. desktop entry (shows up alongside the other Kali applications)
# ----------------------------------------------------------------------------
write_desktop_entry() {  # $1 = target file, $2 = launcher path
  cat > "$1" <<EOF
[Desktop Entry]
Type=Application
Version=1.1
Name=TraceLens
GenericName=OSINT Exposure Platform
Comment=Authorized OSINT and digital exposure intelligence - Discover. Correlate. Assess. Remediate.
Exec=$2
Path=$INSTALL_DIR
Icon=tracelens
Terminal=false
Categories=Network;Security;Utility;X-Kali-InformationGathering;
Keywords=osint;security;reconnaissance;exposure;tracelens;redteam;soc;intelligence;
StartupNotify=true
StartupWMClass=TraceLens
NoDisplay=false
EOF
  chmod 644 "$1"
}

step "Cleaning stale launchers and menu entries..."
# dangling command-line symlink from an uninstalled copy
if [ -L "$LOCAL_BIN/tracelens" ] && [ ! -e "$LOCAL_BIN/tracelens" ]; then
  rm -f "$LOCAL_BIN/tracelens" "$LOCAL_BIN/tracelens-stop" 2>/dev/null || true
fi
# a menu entry whose Exec target no longer exists is dead weight: remove it
if [ -f "$DESKTOP_DIR/tracelens.desktop" ]; then
  OLD_EXEC="$(grep -m1 '^Exec=' "$DESKTOP_DIR/tracelens.desktop" 2>/dev/null | cut -d= -f2-)"
  if [ -n "$OLD_EXEC" ] && [ ! -x "$OLD_EXEC" ]; then
    rm -f "$DESKTOP_DIR/tracelens.desktop" 2>/dev/null || true
  fi
fi
if [ "$SYSTEM_INSTALL" -eq 0 ] && [ -f "/usr/share/applications/tracelens.desktop" ]; then
  OLD_EXEC="$(grep -m1 '^Exec=' /usr/share/applications/tracelens.desktop 2>/dev/null | cut -d= -f2-)"
  if [ -n "$OLD_EXEC" ] && [ ! -x "$OLD_EXEC" ]; then
    warn "Stale system menu entry /usr/share/applications/tracelens.desktop points to $OLD_EXEC (missing)."
    warn "Remove it with:  sudo rm /usr/share/applications/tracelens.desktop"
  fi
fi
ok "done"

step "Registering $APP_NAME in the applications menu..."
# icons (Icon=tracelens is resolved from the hicolor theme dirs)
cp -f "$SRC_DIR/deployment/tracelens-icon.png"    "$ICON_ROOT/512x512/apps/tracelens.png" 2>/dev/null \
  || warn "512px icon not copied (menu entry still works, icon may be generic)."
cp -f "$SRC_DIR/deployment/tracelens-icon-64.png" "$ICON_ROOT/64x64/apps/tracelens.png" 2>/dev/null || true

write_desktop_entry "$DESKTOP_DIR/tracelens.desktop" "$BIN_DIR/tracelens"

if [ "$SYSTEM_INSTALL" -eq 1 ] && [ -n "$USER_DESKTOP_DIR" ]; then
  mkdir -p "$USER_DESKTOP_DIR"
  write_desktop_entry "$USER_DESKTOP_DIR/tracelens.desktop" "/usr/local/bin/tracelens"
  chown "$OWNER_USER:$OWNER_GROUP" "$USER_DESKTOP_DIR/tracelens.desktop" 2>/dev/null || true
fi

# refresh menu/icon caches so the entry appears without a reboot
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
  [ -n "$USER_DESKTOP_DIR" ] && update-desktop-database "$USER_DESKTOP_DIR" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$ICON_ROOT" 2>/dev/null || true
fi
if command -v desktop-file-validate >/dev/null 2>&1; then
  if ! desktop-file-validate "$DESKTOP_DIR/tracelens.desktop" 2>/dev/null; then
    warn "desktop-file-validate reported issues - the entry still works on most desktops."
  fi
fi
# keep ownership sane for system installs (server runs as the invoking user)
if [ "$SYSTEM_INSTALL" -eq 1 ] && [ "$OWNER_USER" != "root" ]; then
  chown -R "$OWNER_USER:$OWNER_GROUP" "$INSTALL_DIR" 2>/dev/null || true
fi
ok "menu entry installed: $DESKTOP_DIR/tracelens.desktop"

# ----------------------------------------------------------------------------
# 9. uninstaller copy + summary
# ----------------------------------------------------------------------------
cp -f "$SRC_DIR/uninstall.sh" "$INSTALL_DIR/uninstall.sh" 2>/dev/null || true

echo ""
echo -e "${GREEN}${BOLD}  Installation complete!${RESET}"
echo -e "  ${BOLD}TraceLens${RESET} now appears in your applications menu:"
echo -e "    ${BOLD}Applications${RESET} -> search ${BOLD}TraceLens${RESET} -> click to launch"
echo -e "  (If it is not listed yet, log out and back in once, or run:"
echo -e "   ${CYAN}update-desktop-database $DESKTOP_DIR${RESET})"
echo ""
echo -e "  First launch tips"
echo -e "    - TraceLens opens in its ${BOLD}own application window${RESET} - no login screen; the app"
echo -e "      signs in to the local service automatically."
echo -e "    - URL (if ever needed):       ${CYAN}http://127.0.0.1:$PORT${RESET}"
echo -e "    - A sample workspace (labeled ${YELLOW}SAMPLE DATA${RESET}) is ready to explore."
echo -e "    - For live intelligence scans, create an assessment under ${BOLD}New Assessment${RESET} first."
echo -e "    - Optional API keys (Have I Been Pwned, GitHub) go under ${BOLD}Integrations${RESET};"
echo -e "      without them those specific sources report 'unconfigured' - nothing is invented."
echo ""
echo -e "  Command line"
echo -e "    tracelens          start/open the app (auto-picks a free port if 8765 is busy)"
echo -e "    tracelens-stop     stop the background server"
echo ""
echo -e "  Logs:            $LOG_DIR/tracelens.log"
echo -e "  Documentation:   $SRC_DIR/docs/INSTALL.md"
echo -e "  Uninstall:       bash $SRC_DIR/uninstall.sh"
echo ""

# ----------------------------------------------------------------------------
# 10. optional immediate launch (interactive terminals only)
# ----------------------------------------------------------------------------
if [ -t 0 ] && [ "${TRACLENS_NO_LAUNCH:-0}" != "1" ]; then
  read -r -p "Launch TraceLens now? [Y/n] " answer || answer="n"
  case "${answer:-Y}" in
    [nN]* ) : ;;
    * )
      "$BIN_DIR/tracelens" || true
      ;;
  esac
fi
