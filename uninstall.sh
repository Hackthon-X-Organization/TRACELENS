#!/usr/bin/env bash
# TraceLens uninstaller: removes the desktop entry, launchers and (optionally) data.
#   bash uninstall.sh          keep the database/reports (installed dir is cleaned)
#   bash uninstall.sh --purge  also delete the database, reports and logs
if [ -z "${BASH_VERSION:-}" ]; then exec bash "$0" "$@"; fi
set -uo pipefail

PURGE=0
[ "${1:-}" = "--purge" ] && PURGE=1

BOLD="\033[1m"; CYAN="\033[36m"; GREEN="\033[32m"; YELLOW="\033[33m"; RESET="\033[0m"

CANDIDATE_DIRS=()
[ -d "/opt/tracelens" ] && CANDIDATE_DIRS+=("/opt/tracelens")
[ -d "$HOME/.tracelens" ] && CANDIDATE_DIRS+=("$HOME/.tracelens")

if [ ${#CANDIDATE_DIRS[@]} -eq 0 ]; then
  echo -e "${YELLOW}[!]${RESET} No TraceLens installation found (looked in /opt/tracelens and ~/.tracelens)."
  echo -e "${GREEN}[+]${RESET} Removing leftover menu entries and launchers anyway..."
fi

for INSTALL_DIR in "${CANDIDATE_DIRS[@]:-}"; do
  [ -n "$INSTALL_DIR" ] || continue
  echo -e "${CYAN}[*]${RESET} Stopping TraceLens ($INSTALL_DIR)..."
  "$INSTALL_DIR/bin/tracelens-stop" 2>/dev/null || \
    pkill -f "uvicorn app.main:app --host 127.0.0.1" 2>/dev/null || true
done

echo -e "${CYAN}[*]${RESET} Removing desktop entries and icons..."
rm -f "$HOME/.local/share/applications/tracelens.desktop"
rm -rf "$HOME/.local/share/icons/hicolor/512x512/apps/tracelens.png" \
       "$HOME/.local/share/icons/hicolor/64x64/apps/tracelens.png"
if [ "$(id -u)" -eq 0 ]; then
  rm -f /usr/share/applications/tracelens.desktop
  rm -f /usr/share/icons/hicolor/512x512/apps/tracelens.png \
        /usr/share/icons/hicolor/64x64/apps/tracelens.png
  # drop the per-user shadow copy of the sudo-invoking user, if present
  for UHOME in $(getent passwd 2>/dev/null | cut -d: -f6); do
    rm -f "$UHOME/.local/share/applications/tracelens.desktop" 2>/dev/null
  done
fi
command -v update-desktop-database >/dev/null 2>&1 && \
  update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
command -v update-desktop-database >/dev/null 2>&1 && [ "$(id -u)" -eq 0 ] && \
  update-desktop-database /usr/share/applications 2>/dev/null || true

echo -e "${CYAN}[*]${RESET} Removing command-line links..."
rm -f "$HOME/.local/bin/tracelens" "$HOME/.local/bin/tracelens-stop"
if [ "$(id -u)" -eq 0 ]; then
  rm -f /usr/local/bin/tracelens /usr/local/bin/tracelens-stop
fi

echo -e "${CYAN}[*]${RESET} Removing the app-window browser profile..."
rm -rf "$HOME/.cache/tracelens-browser"

for INSTALL_DIR in "${CANDIDATE_DIRS[@]:-}"; do
  [ -n "$INSTALL_DIR" ] || continue
  if [ "$PURGE" -eq 1 ]; then
    rm -rf "$INSTALL_DIR"
    echo -e "${GREEN}[+]${RESET} Removed $INSTALL_DIR (including data)."
  else
    rm -rf "$INSTALL_DIR/app" "$INSTALL_DIR/venv" "$INSTALL_DIR/bin" \
           "$INSTALL_DIR/scripts" "$INSTALL_DIR/uninstall.sh"
    echo -e "${YELLOW}[!]${RESET} Application removed; data kept at $INSTALL_DIR/data"
    echo -e "    Delete it too with:  bash $0 --purge"
  fi
done

echo -e "${GREEN}[+]${RESET} TraceLens uninstalled."
