"""Одноразовое уточнение координат мест по адресам (OpenStreetMap Nominatim).

Запуск:  python tools/geocode.py          — обновить все места
         python tools/geocode.py --dry    — только показать, что нашлось

Для каждого места пробуются запросы из поля "geocode" по порядку (сначала точный адрес,
потом населённый пункт). Найденные координаты записываются в lat/lon, а в поле
"precision" ставится "address" или "settlement". Места с "precision": "manual"
не трогаются — так можно закрепить координаты, поставленные вручную.

Политика Nominatim: не чаще 1 запроса в секунду и обязательный User-Agent.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "attractions.json"
UA = "verhnedon-bot-geocoder/1.0 (one-time data preparation)"
BBOX_LAT = (49.2, 50.3)   # грубая рамка Верхнедонского района — отсекает чужие совпадения
BBOX_LON = (40.5, 42.2)


def search(query: str):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "limit": 1, "accept-language": "ru"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.load(r)
    time.sleep(1.1)
    if not res:
        return None
    lat, lon = float(res[0]["lat"]), float(res[0]["lon"])
    if not (BBOX_LAT[0] <= lat <= BBOX_LAT[1] and BBOX_LON[0] <= lon <= BBOX_LON[1]):
        print(f"    (отброшено: вне района, {lat:.4f}, {lon:.4f})")
        return None
    return lat, lon


def main():
    dry = "--dry" in sys.argv
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    for a in raw["attractions"] + raw.get("bases", []):
        if a.get("precision") == "manual":
            print(f"= {a['title']}: вручную, пропуск")
            continue
        found = None
        for query, precision in a.get("geocode", []):
            print(f"? {a['title']}: {query}")
            try:
                found = search(query)
            except Exception as e:
                print(f"    ошибка запроса: {e}")
            if found:
                a_lat, a_lon = found
                print(f"  ✓ {a_lat:.5f}, {a_lon:.5f} ({precision})")
                if not dry:
                    a["lat"], a["lon"], a["precision"] = round(a_lat, 5), round(a_lon, 5), precision
                break
        if not found:
            print(f"  ✗ не найдено — оставлены прежние координаты ({a['lat']}, {a['lon']}); "
                  f"впишите вручную и поставьте precision: manual")
    if not dry:
        DATA.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Готово, data/attractions.json обновлён.")


if __name__ == "__main__":
    main()
