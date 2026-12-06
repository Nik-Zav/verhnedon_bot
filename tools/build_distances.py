"""Одноразовый расчёт пеших расстояний между ВСЕМИ местами → data/distances.json.

Запуск (нужен интернет, VPN не нужен только для самого бота):
    python tools/build_distances.py            # реальные расстояния по пешеходным дорогам (OSM)
    python tools/build_distances.py --estimate # без интернета: по прямой × 1,3 (приблизительно)

Запускайте после python tools/geocode.py и после любого изменения координат.
Бот сверяет «отпечаток» координат и, если файл устарел, сам переключается на оценку по прямой.
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from routing import coords_hash, estimate_matrix  # noqa: E402

DATA = ROOT / "data" / "attractions.json"
OUT = ROOT / "data" / "distances.json"
URL = "https://routing.openstreetmap.de/routed-foot/table/v1/driving/{coords}?annotations=distance"


def main() -> None:
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    points = {x["id"]: (x["lat"], x["lon"]) for x in raw["attractions"] + raw.get("bases", [])}
    ids = list(points)

    if "--estimate" in sys.argv:
        dist, source = estimate_matrix(points), "estimate"
        matrix = [[dist[a][b] for b in ids] for a in ids]
    else:
        coords = ";".join(f"{points[i][1]:.6f},{points[i][0]:.6f}" for i in ids)
        req = urllib.request.Request(URL.format(coords=coords), headers={"User-Agent": "verhnedon-bot-prep/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.load(r)
        if res.get("code") != "Ok" or any(v is None for row in res["distances"] for v in row):
            raise SystemExit("Сервис не смог построить маршруты между всеми точками. "
                             "Проверьте координаты (точка может стоять вне дорог/в чужом регионе) "
                             "или используйте --estimate.")
        matrix, source = res["distances"], "osrm"

    OUT.write_text(json.dumps({
        "source": source,
        "coords_hash": coords_hash(points),
        "ids": ids,
        "dist_m": [[round(v) for v in row] for row in matrix],
    }, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Готово: {OUT.relative_to(ROOT)} ({len(ids)} точек, источник: {source})")


if __name__ == "__main__":
    main()
