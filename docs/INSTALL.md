# TraceLens Installation Guide

## A. Desktop install on Kali Linux (recommended)

Requirements: Python 3.10+ and `python3-venv`. On a fresh Kali:

```bash
sudo apt update
sudo apt install -y python3 python3-venv
```

Install (extract the zip first):

```bash
unzip TraceLens-1.0.0.zip
cd tracelens
bash install.sh
```

The installer:

1. verifies prerequisites
2. installs the backend into an isolated virtualenv (`~/.tracelens/venv`, or
   `/opt/tracelens/venv` for sudo installs)
3. installs the pre-built frontend bundle (no Node.js needed)
4. generates a 48-byte secret key (used for JWT signing and API-key encryption)
5. applies Alembic migrations and seeds the labeled demo workspace
6. registers **TraceLens** in the applications menu next to the other Kali
   tools, refreshes the menu database and icon caches
7. installs `tracelens` / `tracelens-stop` commands on your PATH
8. offers to launch TraceLens immediately (interactive terminals)

### Install modes

| You run | Install dir | Menu entry | `tracelens` command |
|---|---|---|---|
| `bash install.sh` (normal user) | `~/.tracelens` | `~/.local/share/applications/tracelens.desktop` | `~/.local/bin/tracelens` |
| `sudo bash install.sh` | `/opt/tracelens` (owned by your user) | `/usr/share/applications/tracelens.desktop` + your user menu | `/usr/local/bin/tracelens` |

### Using the app

- Open from the menu (**Applications -> TraceLens**) or run `tracelens`.
- TraceLens opens in its **own application window** (Chromium/Chrome app mode;
  falls back to a separate Firefox window, then to your default browser). It
  is a normal desktop app - no browser tabs, no URL bar.
- **There is no login screen.** TraceLens is a single-machine tool: the UI
  signs in to the local service automatically (loopback-only endpoint) and
  opens straight onto the dashboard. The server listens on
  `http://127.0.0.1:8765` and the launcher automatically picks the next free
  port (8766-8785) if 8765 is busy.
- Stop the background server with `tracelens-stop`.
- Optional keys (Have I Been Pwned, GitHub token) go under **Integrations**
  inside the app; without them those specific sources report "unconfigured"
  instead of inventing data.
- The demo workspace contains only clearly labeled `SAMPLE DATA`. For live
  scans, create an assessment under **New Assessment** (targets in its scope
  are the only ones real scans may touch).

### Logs and data

| Path (user install) | Path (sudo install) | Purpose |
|---|---|---|
| `~/.tracelens/data/tracelens.db` | `/opt/tracelens/data/tracelens.db` | SQLite database (back this up) |
| `~/.tracelens/data/reports/` | `/opt/tracelens/data/reports/` | generated PDF/HTML/JSON reports |
| `~/.tracelens/logs/tracelens.log` | `/opt/tracelens/logs/tracelens.log` | server log |

Backup: `sqlite3 <install-dir>/data/tracelens.db ".backup backup.db"` while the
server is stopped.

### Uninstall

```bash
bash uninstall.sh            # keeps the database/reports
bash uninstall.sh --purge    # also deletes the database/reports/logs
```

Removes the menu entry, launchers and (with `--purge`) the data directory.
The uninstaller handles both install modes automatically.

## B. Manual install (any Linux/macOS)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m alembic upgrade head
export TRACLENS_SECRET_KEY=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
export TRACLENS_DEMO_MODE=true
python ../scripts/seed_demo.py
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

In a second terminal (optional, for hot-reload UI development):

```bash
cd frontend && npm install && npm run dev
```

## C. Docker

```bash
cp .env.example .env    # set TRACLENS_SECRET_KEY and TRACLENS_BOOTSTRAP_ADMIN_PASSWORD
docker compose up --build -d
```

The stack builds the frontend, runs Alembic migrations and serves the UI +
API on port 8765. Volumes: `pgdata` (when using the bundled Postgres profile)
and `reports`.

## Configuration reference

See [.env.example](../.env.example). Important variables:

| Variable | Purpose |
|---|---|
| `TRACLENS_SECRET_KEY` | JWT + API-key encryption source (REQUIRED, keep long and random) |
| `TRACLENS_DATABASE_URL` | SQLite default; PostgreSQL for production |
| `TRACLENS_SCAN_ALLOWED_HOSTS` | strict outbound allow-list (empty = any public host) |
| `TRACLENS_HIBP_API_KEY` | enables real breach lookups (or configure in-app under Integrations) |
| `TRACLENS_GITHUB_TOKEN` | raises GitHub API rate limits |
| `TRACLENS_DEMO_MODE` | seeds the labeled demo workspace on first start |

## Troubleshooting

### "It installed, but nothing opens and it is not in the applications menu"

This is almost always one of three causes - check them in order:

1. **Mixed install locations.** If you first ran `sudo bash install.sh` and
   later ran it without sudo (or the other way round), you have two installs
   and your menu only knows about one of them. Check what exists:

   ```bash
   ls -d /opt/tracelens ~/.tracelens 2>/dev/null
   ls /usr/share/applications/tracelens.desktop \
      ~/.local/share/applications/tracelens.desktop 2>/dev/null
   ```

   Clean everything and reinstall once, in one mode:

   ```bash
   sudo bash uninstall.sh --purge   # if /opt/tracelens exists
   bash uninstall.sh --purge        # if ~/.tracelens exists
   bash install.sh                  # pick ONE mode and stick to it
   ```

2. **Menu cache not refreshed.** The entry is installed but the menu has not
   picked it up yet:

   ```bash
   update-desktop-database ~/.local/share/applications 2>/dev/null
   sudo update-desktop-database /usr/share/applications 2>/dev/null
   ```

   Then log out and back in (GNOME/XFCE cache the menu per session). The app
   also always launches from a terminal: just run `tracelens`.

3. **`~/.local/bin` is not on `PATH`.** If `tracelens` is "command not found"
   but the menu entry exists, open a new terminal (the installer adds the PATH
   line to your shell rc file) or run it directly: `~/.tracelens/bin/tracelens`.

The installer prints the exact menu location it used - scroll to the end of
its output to verify. The server is started in the background and the browser
only opens once `/health` answers; if startup fails, the launcher prints the
last lines of the log so the cause is visible.

### Other symptoms

| Symptom | Fix |
|---|---|
| `python3 venv module missing` | `sudo apt install -y python3-venv` |
| Port already in use | the launcher auto-selects the next free port (8766-8785); or set `TRACLENS_PORT=8766` in the install dir's `.env` |
| Browser does not open | the launcher verifies the app window actually started and falls back through Chromium/Chrome app mode -> separate Firefox window -> xdg-open/gio/sensible-browser; if everything fails it prints the URL - copy it into any browser. Logs in `<install-dir>/logs/` |
| An OLD TraceLens window/behavior persists after reinstall | the installer stops the previous server automatically; if one survived (`pkill -f "uvicorn app.main:app"`), then launch TraceLens again - the launcher detects an outdated server version and restarts it |
| Menu shows two TraceLens entries | leftover from a mixed install - see "Mixed install locations" above; dead entries whose target was removed are deleted by install.sh automatically (root-owned ones need `sudo rm`) |
| Menu entry present but no icon | `sudo gtk-update-icon-cache -f /usr/share/icons/hicolor` (or the user equivalent) |
| "GitHub: rate limited (HTTP 403)" in scan results | anonymous GitHub API allows only ~60 requests/hour per IP. Add a free personal access token under **Integrations** (stored encrypted) to raise it to 5000/hour |
| Email module shows a checklist instead of breaches | Have I Been Pwned requires a paid API key - add yours under **Integrations**; the banner on the page links there |
| Scan says "outside the authorized scope" | real scans only touch targets listed in the assessment's scope. The pre-installed sample assessment accepts ANY well-formed target and returns labeled SAMPLE DATA (it never contacts a real source) |
| Everything shows "unconfigured" or a source error | per-source honesty, not a malfunction: add the HIBP/GitHub keys under **Integrations** for full data; scan sources that fail are reported per source while the rest of the scan completes |
| Forgot admin password | not needed for the UI (no login screen); only external API clients need a token - generate one via `POST /api/v1/auth/auto-session` on localhost |
| Scans show source errors | check connectivity; crt.sh/HIBP rate-limit generously - errors are reported per source, scans never fail wholesale |
