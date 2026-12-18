# Local SQLite backup and restore

The supplied scripts are intended for local-development SQLite databases. They are not an enterprise backup service and have not been validated as a disaster-recovery solution.

## Create a backup

From the repository root:

```bash
python scripts/backup_sqlite.py --database him-lan/db.sqlite3 --media-root him-lan/media
```

The script uses SQLite's online backup API to make a consistent database snapshot. If the media folder exists, its files are included. The archive is written under `backups/` with restrictive local file permissions.

## Restore a database

Stop the application first. Then:

```bash
python scripts/restore_sqlite.py --archive backups/<backup-file>.zip --database him-lan/db.sqlite3 --confirm
```

The restore script checks the archive path and SQLite integrity, writes a pre-restore safety copy if a target database exists, and replaces the database only when `--confirm` is provided. Media files are not automatically restored; recover them separately from the archive after reviewing its contents.

After restoration:

```bash
cd him-lan
python manage.py check
python manage.py migrate --check
python manage.py test
```

## Important limitations

- Archives are **not encrypted**. Encrypt them with an approved tool and key-management process before transfer or off-site storage.
- The scripts do not schedule backups, rotate retention, upload to remote storage, provide immutable/WORM storage, monitor backup success, or verify an RPO/RTO.
- A SQLite snapshot does not back up environment secrets, external provider credentials or server configuration.
- Restrict archive access. Backups may contain sensitive data even though this project must only use synthetic records.
- A restore has not yet been exercised by the project's CI workflow. Perform and document a restore rehearsal before relying on any backup.
- Do not use this process as a production hospital disaster-recovery plan.
