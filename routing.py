"""Построение маршрутов БЕЗ сетевых запросов и без геолокации.

Расстояния между всеми местами заранее считаются скриптом tools/build_distances.py
и лежат в data/distances.json. Во время работы бот берёт их оттуда, поэтому
маршрут строится мгновенно и не зависит ни от внешних сервисов, ни от VPN.

* Порядок обхода — задача коммивояжёра без возврата: точный алгоритм (Held-Karp)
  для небольшого числа точек, иначе эвристика.
* Участки длиннее WALK_LEG_LIMIT_M считаются «переездами», по ним маршрут
  делится на пешие блоки.
* Маршрут можно разбить на дни (разбиение подряд идущих точек с минимальным
  временем самого загруженного дня).
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

WALK_SPEED_KMH = 4.8
CAR_SPEED_KMH = 50.0
WALK_LEG_LIMIT_M = 3000
DETOUR = 1.3
EXACT_LIMIT = 13  # максимум точек для точного перебора


# ---------- расстояния ----------

def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def coords_hash(points: dict[str, tuple[float, float]]) -> str:
    """Отпечаток координат: если они изменились, а distances.json не пересчитан, бот это заметит."""
    payload = json.dumps(sorted((k, round(v[0], 5), round(v[1], 5)) for k, v in points.items()))
    return hashlib.sha1(payload.encode()).hexdigest()[:12]


def estimate_matrix(points: dict[str, tuple[float, float]]) -> dict[str, dict[str, float]]:
    return {
        a: {b: (0.0 if a == b else haversine_m(pa, pb) * DETOUR) for b, pb in points.items()}
        for a, pa in points.items()
    }


class DistanceMatrix:
    def __init__(self, dist: dict[str, dict[str, float]], source: str):
        self.dist = dist
        self.source = source  # 'osrm' — по дорогам, 'estimate' — оценка по прямой

    def d(self, a: str, b: str) -> float:
        return 0.0 if a == b else self.dist[a][b]


def load_matrix(path: Path, points: dict[str, tuple[float, float]]) -> DistanceMatrix:
    """Читает data/distances.json. Если файла нет или координаты с тех пор менялись —
    возвращает оценку по прямой (source='estimate')."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        ids = raw["ids"]
        if raw.get("coords_hash") == coords_hash(points) and set(ids) == set(points):
            dist = {a: {b: float(raw["dist_m"][i][j]) for j, b in enumerate(ids)} for i, a in enumerate(ids)}
            return DistanceMatrix(dist, raw.get("source", "osrm"))
    except (OSError, KeyError, ValueError, TypeError, IndexError):
        pass
    return DistanceMatrix(estimate_matrix(points), "estimate")


# ---------- коммивояжёр ----------

def _held_karp(d, s):
    n = len(d)
    others = [i for i in range(n) if i != s]
    k = len(others)
    if k == 0:
        return [s]
    INF = float("inf")
    size = 1 << k
    dp = [[INF] * k for _ in range(size)]
    parent = [[-1] * k for _ in range(size)]
    for j in range(k):
        dp[1 << j][j] = d[s][others[j]]
    for mask in range(size):
        for j in range(k):
            cur = dp[mask][j]
            if cur == INF or not (mask >> j) & 1:
                continue
            for t in range(k):
                if (mask >> t) & 1:
                    continue
                nm = mask | (1 << t)
                c = cur + d[others[j]][others[t]]
                if c < dp[nm][t]:
                    dp[nm][t] = c
                    parent[nm][t] = j
    full = size - 1
    j = min(range(k), key=lambda x: dp[full][x])
    path, mask = [], full
    while j != -1:
        path.append(others[j])
        pj = parent[mask][j]
        mask ^= 1 << j
        j = pj
    path.append(s)
    path.reverse()
    return path


def _heuristic(d, s):
    n = len(d)
    unvisited = set(range(n)) - {s}
    path = [s]
    while unvisited:
        nxt = min(unvisited, key=lambda x: d[path[-1]][x])
        path.append(nxt)
        unvisited.remove(nxt)
    improved = True
    while improved:
        improved = False
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                a, b, c = path[i - 1], path[i], path[j]
                e = path[j + 1] if j + 1 < n else None
                old = d[a][b] + (d[c][e] if e is not None else 0)
                new = d[a][c] + (d[b][e] if e is not None else 0)
                if new < old - 1e-9:
                    path[i:j + 1] = reversed(path[i:j + 1])
                    improved = True
    return path


def solve_open_path(d: list[list[float]], start: int | None = None) -> list[int]:
    """Кратчайший путь через все вершины без возврата. start=None — начало выбирается оптимально."""
    n = len(d)
    if n == 0:
        return []
    if start is None:
        dd = [row[:] + [0.0] for row in d]
        dd.append([0.0] * (n + 1))
        s = n  # фиктивная вершина с нулевыми рёбрами
    else:
        dd, s = d, start
    path = _held_karp(dd, s) if len(dd) - 1 <= EXACT_LIMIT else _heuristic(dd, s)
    return [i for i in path if i < n]


# ---------- план ----------

@dataclass
class Leg:
    dist_m: float
    walkable: bool

    @property
    def minutes(self) -> float:
        speed = WALK_SPEED_KMH if self.walkable else CAR_SPEED_KMH
        return max(1.0, self.dist_m / 1000 / speed * 60)


@dataclass
class Plan:
    order: list[str]          # id мест в порядке обхода
    legs: list[Leg]           # участки между соседними местами (len = len(order) - 1)
    start_leg: Leg | None     # участок от «базы» (например, центра Казанской) до первого места
    start_id: str | None      # id базы, если старт не с одного из мест
    source: str               # 'osrm' | 'estimate'

    @property
    def all_legs(self) -> list[Leg]:
        return ([self.start_leg] if self.start_leg else []) + self.legs


def _leg(dist_m: float) -> Leg:
    return Leg(dist_m=dist_m, walkable=dist_m <= WALK_LEG_LIMIT_M)


def plan_route(m: DistanceMatrix, stop_ids: list[str], start: str | None = None) -> Plan:
    """stop_ids — выбранные места. start:
       None — начало подбирается оптимально;
       id одного из мест — маршрут начнётся с него;
       id «базы» (не из stop_ids) — маршрут начнётся от неё."""
    stops = list(dict.fromkeys(stop_ids))
    base = start if start and start not in stops else None
    nodes = ([base] if base else []) + stops
    d = [[m.d(a, b) for b in nodes] for a in nodes]
    if base:
        path = solve_open_path(d, 0)[1:]
    elif start in stops:
        path = solve_open_path(d, nodes.index(start))
    else:
        path = solve_open_path(d)
    order = [nodes[i] for i in path]
    legs = [_leg(d[path[k]][path[k + 1]]) for k in range(len(path) - 1)]
    start_leg = _leg(d[0][path[0]]) if base and path else None
    return Plan(order=order, legs=legs, start_leg=start_leg, start_id=base, source=m.source)


def split_days(plan: Plan, visit_minutes: list[int], k: int) -> list[tuple[int, int]]:
    """Делит маршрут на k дней (подряд идущие точки), минимизируя самый длинный день.
    Возвращает диапазоны [i, j) позиций в plan.order."""
    n = len(plan.order)
    k = max(1, min(k, n))

    def cost(i: int, j: int) -> float:
        return sum(visit_minutes[i:j]) + sum(plan.legs[t].minutes for t in range(i, j - 1))

    INF = float("inf")
    dp = [[INF] * (n + 1) for _ in range(k + 1)]
    cut = [[0] * (n + 1) for _ in range(k + 1)]
    dp[0][0] = 0.0
    for g in range(1, k + 1):
        for j in range(g, n + 1):
            for i in range(g - 1, j):
                c = max(dp[g - 1][i], cost(i, j))
                if c < dp[g][j]:
                    dp[g][j], cut[g][j] = c, i
    ranges, j = [], n
    for g in range(k, 0, -1):
        i = cut[g][j]
        ranges.append((i, j))
        j = i
    return ranges[::-1]
