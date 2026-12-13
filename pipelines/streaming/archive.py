"""Durable, immutable archives addressed by Kafka coordinates."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def _path(root: Path, record: dict) -> Path:
    return (root / f"topic={record['topic']}" / f"partition={record['partition']}"
            / f"{record['offset']:020d}.json")


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_record(path: Path, record: dict) -> None:
    content = (json.dumps(record, sort_keys=True) + "\n").encode("utf-8")
    if not path.exists():
        with NamedTemporaryFile(dir=path.parent, prefix=".archive-", delete=False) as stream:
            temp = Path(stream.name)
            try:
                stream.write(content)
                stream.flush()
                os.fchmod(stream.fileno(), 0o644)
                os.fsync(stream.fileno())
                try:
                    os.link(temp, path)
                except FileExistsError:
                    # Another attempt published the same offset.
                    pass
                else:
                    return
            finally:
                temp.unlink()
    if path.read_bytes() != content:
        raise RuntimeError(f"Archive already contains different data at {path}")


def archive_records(root: Path, records: list[dict]) -> None:
    partitions = set()
    for record in records:
        path = _path(root, record)
        if path.parent not in partitions:
            path.parent.mkdir(parents=True, exist_ok=True)
            _sync_directory(root)
            _sync_directory(path.parent.parent)
            partitions.add(path.parent)
        _write_record(path, record)
    for partition in partitions:
        _sync_directory(partition)


def archived_rejection(root: Path, record: dict) -> str | None:
    """Keep a durable rejection even if the database transaction did not commit."""
    path = _path(root, record)
    try:
        archived = json.loads(path.read_bytes())
    except FileNotFoundError:
        return None
    if not isinstance(archived, dict):
        raise RuntimeError(f"Invalid quarantine archive at {path}")
    reason = archived.pop("reason", None)
    if archived != record or not isinstance(reason, str) or not reason:
        raise RuntimeError(f"Invalid quarantine archive at {path}")
    return reason
