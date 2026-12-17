#!/usr/bin/env python3
"""Restore a SQLite snapshot after creating a pre-restore safety copy."""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--database", type=Path, default=Path("him-lan/db.sqlite3"))
    parser.add_argument("--confirm", action="store_true", help="required to replace the target database")
    args = parser.parse_args()

    if not args.confirm:
        parser.error("Refusing to restore without --confirm.")
    archive_path = args.archive.resolve()
    database_path = args.database.resolve()
    if not archive_path.is_file():
        parser.error(f"Backup archive not found: {archive_path}")

    os.umask(0o077)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="hims-restore-") as temp_dir:
        extracted_db = Path(temp_dir) / "restored.sqlite3"
        with zipfile.ZipFile(archive_path, "r") as archive:
            names = archive.namelist()
            if "db.sqlite3" not in names:
                parser.error("Archive does not contain db.sqlite3.")
            for name in names:
                member = PurePosixPath(name)
                if member.is_absolute() or ".." in member.parts:
                    parser.error(f"Unsafe archive member path: {name}")
            with archive.open("db.sqlite3") as source, extracted_db.open("wb") as destination:
                shutil.copyfileobj(source, destination)

        restored = sqlite3.connect(extracted_db)
        try:
            integrity = restored.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"Restored database failed integrity check: {integrity}")
        finally:
            restored.close()

        if database_path.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            safety_copy = database_path.with_name(
                f"{database_path.name}.pre-restore-{stamp}.bak"
            )
            shutil.copy2(database_path, safety_copy)
            safety_copy.chmod(0o600)
            print(f"Pre-restore safety copy: {safety_copy}")

        os.replace(extracted_db, database_path)
        database_path.chmod(0o600)

    print(f"Database restored: {database_path}")
    print("Media files are not restored automatically; recover them separately if required.")
    print("Run Django checks and verify application behavior before reopening access.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
