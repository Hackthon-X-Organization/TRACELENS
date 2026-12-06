#!/usr/bin/env python3
"""Standalone TraceLens demo-workspace seeder.

Usage (from backend/ with the venv active, or via install.sh):
    python scripts/seed_demo.py [--force]

Creates the clearly-labeled demonstration organization, users, workspace,
assessment and sample findings. Idempotent: re-running does not duplicate.
All sample records carry is_demo=True and "(Sample Data)" markers.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Support these layouts:
#   source repo : <repo>/backend/app/...   (script in <repo>/scripts/)     -> path <repo>/backend
#   installed   : <install>/app/app/...    (script in <install>/scripts/) -> path <install>/app
_ROOT = Path(__file__).resolve().parents[1]
for _c in (_ROOT / "backend", _ROOT / "app", _ROOT):
    if (_c / "app" / "main.py").exists():
        if str(_c) not in sys.path:
            sys.path.insert(0, str(_c))
        break


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the TraceLens demo workspace")
    parser.add_argument("--force", action="store_true", help="reseed even if the demo users exist")
    args = parser.parse_args()

    from app.core.bootstrap import ensure_bootstrap_admin
    from app.core.demo_seed import demo_credentials, seed_demo_workspace
    from app.database.session import SessionLocal, create_all

    create_all()
    db = SessionLocal()
    try:
        # bootstrap the administrator from settings first (mirrors server startup),
        # so install.sh-generated credentials stay valid.
        ensure_bootstrap_admin(db)
        result = seed_demo_workspace(db, force=args.force)
        print(result["detail"])
        creds = result.get("credentials", {})
        if creds and not args.force:
            print("\nDemo credentials (sample data, clearly labeled in the UI):")
            for role, c in creds.items():
                print(f"  {role:<16} {c['email']}  /  {c['password']}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
