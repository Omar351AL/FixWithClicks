"""Read-only component reference library backed by JSON records in ``data/``.

Every characteristic references a source document, and every record carries a
``verification_status`` so the UI and the model can tell transcribed values from
values that have been independently verified. Nothing is invented at runtime: unknown
part numbers return ``None``.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_DATA_DIR = Path(__file__).parent / "data"


def _norm(part: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", part.upper())


class ComponentLibrary:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self._records = sorted(records, key=lambda r: r["part_number"])
        self._index: dict[str, dict[str, Any]] = {}
        for rec in self._records:
            for name in [rec["part_number"], *rec.get("aliases", [])]:
                self._index[_norm(name)] = rec

    @classmethod
    def load(cls, directory: Path = _DATA_DIR) -> ComponentLibrary:
        records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]
        return cls(records)

    def all(self) -> list[dict[str, Any]]:
        return list(self._records)

    def get(self, component_id: str) -> dict[str, Any] | None:
        return next((r for r in self._records if r["id"] == component_id), None)

    def find(self, part_number: str) -> dict[str, Any] | None:
        return self._index.get(_norm(part_number))

    def search(self, query: str) -> list[dict[str, Any]]:
        q = query.strip().lower()
        if not q:
            return self.all()
        return [
            r
            for r in self._records
            if q in r["part_number"].lower()
            or q in r.get("category", "").lower()
            or q in r.get("description", "").lower()
            or any(q in a.lower() for a in r.get("aliases", []))
        ]


@lru_cache
def get_component_library() -> ComponentLibrary:
    return ComponentLibrary.load()
