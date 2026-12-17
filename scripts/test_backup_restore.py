#!/usr/bin/env python3
"""Smoke-test local SQLite backup and restore utilities using temporary synthetic data."""
from __future__ import annotations

import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def main() -> int:
    repository_root = Path(__file__).resolve().parent.parent
    backup_script = repository_root / "scripts" / "backup_sqlite.py"
    restore_script = repository_root / "scripts" / "restore_sqlite.py"

    with tempfile.TemporaryDirectory(prefix="hims-backup-test-") as temp_dir:
        root = Path(temp_dir)
        database = root / "test.sqlite3"
        media_root = root / "media"
        output_dir = root / "backups"
        media_root.mkdir()

        connection = sqlite3.connect(database)
        try:
            connection.execute("CREATE TABLE smoke_test (value TEXT NOT NULL)")
            connection.execute(
                "INSERT INTO smoke_test(value) VALUES (?)", ("original-value",)
            )
            connection.commit()
        finally:
            connection.close()

        (media_root / "synthetic.txt").write_text(
            "synthetic media fixture", encoding="utf-8"
        )

        subprocess.run(
            [
                sys.executable,
                str(backup_script),
                "--database",
                str(database),
                "--media-root",
                str(media_root),
                "--output-dir",
                str(output_dir),
            ],
            check=True,
            cwd=repository_root,
        )

        archives = list(output_dir.glob("*.zip"))
        if len(archives) != 1:
            raise AssertionError(f"Expected one archive; found {len(archives)}")
        archive_path = archives[0]
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())
            if "db.sqlite3" not in names:
                raise AssertionError("Backup archive does not contain the database")
            if "media/synthetic.txt" not in names:
                raise AssertionError("Backup archive does not contain media fixture")
            if "manifest.json" not in names:
                raise AssertionError("Backup archive does not contain its manifest")

        connection = sqlite3.connect(database)
        try:
            connection.execute(
                "UPDATE smoke_test SET value = ?", ("modified-after-backup",)
            )
            connection.commit()
        finally:
            connection.close()

        subprocess.run(
            [
                sys.executable,
                str(restore_script),
                "--archive",
                str(archive_path),
                "--database",
                str(database),
                "--confirm",
            ],
            check=True,
            cwd=repository_root,
        )

        connection = sqlite3.connect(database)
        try:
            restored_value = connection.execute(
                "SELECT value FROM smoke_test"
            ).fetchone()[0]
        finally:
            connection.close()
        if restored_value != "original-value":
            raise AssertionError(
                f"Database restore returned {restored_value!r}, expected original-value"
            )

        safety_copies = list(root.glob("test.sqlite3.pre-restore-*.bak"))
        if len(safety_copies) != 1:
            raise AssertionError("Restore did not create one pre-restore safety copy")

    print("SQLite backup/restore smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
