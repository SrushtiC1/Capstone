"""Standalone database initialization and seeding CLI script."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal, init_db
from app.services.seed_service import reset_demo_data, seed_initial_data_if_empty


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize and seed the BakeFlow AI database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset transactional tables and re-seed the initial challenge dataset.",
    )
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        if args.reset:
            reset_demo_data(db)
            print("Database reset and re-seeded with initial challenge dataset.")
        else:
            seeded = seed_initial_data_if_empty(db)
            if seeded:
                print("Database initialized and seeded with initial challenge dataset.")
            else:
                print("Database already initialized and populated (skipped duplicate seeding).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
