"""Каталог достопримечательностей (из JSON) и выбор пользователей (в JSON-файле)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


class Catalog:
    def __init__(self, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.items: list[dict] = raw["attractions"]
        self.bases: list[dict] = raw.get("bases", [])
        self.base_by_id = {b["id"]: b for b in self.bases}
        self.presets: list[dict] = raw.get("presets", [])
        self.categories: dict[str, str] = raw.get("categories", {})
        self.by_id = {a["id"]: a for a in self.items}
        self.points: dict[str, tuple[float, float]] = {
            x["id"]: (x["lat"], x["lon"]) for x in self.items + self.bases
        }
        self._validate()

    def _validate(self) -> None:
        assert len(self.by_id) == len(self.items), "Повторяющиеся id в attractions.json"
        for a in self.items:
            for key in ("id", "title", "description", "lat", "lon"):
                assert a.get(key) is not None, f"{a.get('id')}: нет поля {key}"
            assert len(a["id"]) <= 24, f"{a['id']}: id слишком длинный для callback_data"
        assert not (set(self.by_id) & set(self.base_by_id)), "id баз и мест пересекаются"
        for p in self.presets:
            for i in p["items"]:
                assert i in self.by_id, f"Подборка {p['id']}: неизвестное место {i}"
            assert p.get("start") is None or p["start"] in self.base_by_id or p["start"] in p["items"], \
                f"Подборка {p['id']}: неизвестный старт"


class UserStore:
    """Хранит выбранные места пользователей. Переживает перезапуск бота."""

    def __init__(self, path: Path):
        self.path = path
        self._d: dict[str, list[str]] = {}
        if path.exists():
            try:
                self._d = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._d = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self._d, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    def get(self, uid: int) -> list[str]:
        return list(self._d.get(str(uid), []))

    def toggle(self, uid: int, item_id: str) -> bool:
        """Возвращает True, если место теперь выбрано."""
        cur = self.get(uid)
        if item_id in cur:
            cur.remove(item_id)
            chosen = False
        else:
            cur.append(item_id)
            chosen = True
        self._d[str(uid)] = cur
        self._save()
        return chosen

    def set(self, uid: int, ids: list[str]) -> None:
        self._d[str(uid)] = list(dict.fromkeys(ids))
        self._save()

    def clear(self, uid: int) -> None:
        self.set(uid, [])
