"""Create the tables and load the sample data.

This lived inside setup.ps1 as a `python -c` here-string until Windows
PowerShell 5.1 mangled it: it strips the double quotes when handing a
multi-line string to a native command, so python received a truncated
script and reported `'(' was never closed`. A real file has no quoting
to get wrong.

    .venv\\Scripts\\python scripts\\seed_db.py

Safe to run twice: seed_all() restores only the kinds that are missing, and
reports which it left alone. (The old inline version printed counts that
seed_all only returns for the kinds it actually restored, so a second run
died with a KeyError.)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.seed.loader import seed_all  # noqa: E402
import app.models  # noqa: E402,F401  (registers the tables on Base)


def main() -> int:
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        out = seed_all(db)
        db.commit()
    finally:
        db.close()
    restored = out.get("restored") or []
    kept = out.get("kept") or []
    if restored:
        print("    loaded: " + ", ".join(restored))
    if kept:
        print("    already there, left alone: " + ", ".join(kept))
    print("    syllabus id {}, employer test id {}".format(
        out["syllabus_id"], out["employer_test_id"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
