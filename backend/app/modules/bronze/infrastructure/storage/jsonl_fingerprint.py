import hashlib
import json
from collections.abc import Iterable
from typing import Any


def canonical_json(row: dict[str, Any]) -> str:
    return json.dumps(
        row,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def update_fingerprint_serialized(hasher: Any, canonical_row: str) -> None:
    hasher.update(canonical_row.encode("utf-8"))
    hasher.update(b"\n")


def update_fingerprint(hasher: Any, row: dict[str, Any]) -> None:
    update_fingerprint_serialized(hasher, canonical_json(row))


def fingerprint_rows(rows: Iterable[dict[str, Any]]) -> str:
    hasher = hashlib.sha256()
    for row in rows:
        update_fingerprint(hasher, row)
    return hasher.hexdigest()
