#!/usr/bin/env python3
"""Create a consistent SQLite backup archive. Archives are not encrypted."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("him-lan/db.sqlite3"))
    parser.add_argument("--media-root", type=Path, default=Path("him-lan/media"))
    parser.add_argument("--output-dir", type=Path, default=Path("backups"))
    args = parser.parse_args()

    database = args.database.resolve()
    media_root = args.media_root.resolve()
    if not database.is_file():
        parser.error(f"SQLite database does not exist: {database}")

    os.umask(0o077)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_path = args.output_dir / f"hims-sqlite-{timestamp}.zip"

    with tempfile.TemporaryDirectory(prefix="hims-backup-") as temp_dir:
        snapshot = Path(temp_dir) / "db.sqlite3"
        source = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
        destination = sqlite3.connect(snapshot)
        try:
            source.backup(destination)
            integrity = destination.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        finally:
            destination.close()
            source.close()

        manifest = {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "database_file": "db.sqlite3",
            "database_integrity_check": integrity,
            "media_included": media_root.is_dir(),
            "encryption": "none — encrypt with an approved key-management process before transfer",
        }

        with zipfile.ZipFile(
            archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            archive.write(snapshot, "db.sqlite3")
            if media_root.is_dir():
                for file_path in media_root.rglob("*"):
                    if file_path.is_file():
                        archive.write(
                            file_path,
                            (Path("media") / file_path.relative_to(media_root)).as_posix(),
                        )
            archive.writestr("manifest.json", json.dumps(manifest, indent=2))

    archive_path.chmod(0o600)
    print(f"Backup created: {archive_path}")
    print("WARNING: this archive is not encrypted and may contain sensitive information.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
