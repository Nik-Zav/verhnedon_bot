import itertools, json, random, sys, pathlib, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from routing import (solve_open_path, plan_route, split_days, _heuristic, load_matrix,
                     estimate_matrix, coords_hash, DistanceMatrix)

PTS = {"a": (49.776, 41.137), "b": (49.774, 41.133), "c": (49.95, 41.65), "d": (49.72, 41.45), "base": (49.775, 41.135)}


def cost(d, p):
    return sum(d[a][b] for a, b in zip(p, p[1:]))


def rand_matrix(n):
    pts = [(random.random(), random.random()) for _ in range(n)]
    return [[((a[0]-b[0])**2 + (a[1]-b[1])**2) ** .5 for b in pts] for a in pts]


def test_exact_matches_bruteforce():
    random.seed(1)
    for n in range(2, 8):
        d = rand_matrix(n)
        assert abs(cost(d, solve_open_path(d)) - min(cost(d, p) for p in itertools.permutations(range(n)))) < 1e-9
        best_fixed = min(cost(d, (0,) + p) for p in itertools.permutations(range(1, n)))
        got = solve_open_path(d, start=0)
        assert got[0] == 0 and abs(cost(d, got) - best_fixed) < 1e-9


def test_heuristic_is_valid_permutation():
    p = _heuristic(rand_matrix(15), 0)
    assert sorted(p) == list(range(15)) and p[0] == 0


def test_plan_modes_offline():
    m = DistanceMatrix(estimate_matrix(PTS), "estimate")
    free = plan_route(m, ["a", "b", "c", "d"])
    assert sorted(free.order) == ["a", "b", "c", "d"] and free.start_leg is None
    fixed = plan_route(m, ["a", "b", "c", "d"], start="c")
    assert fixed.order[0] == "c" and fixed.start_leg is None
    based = plan_route(m, ["a", "b", "c", "d"], start="base")
    assert based.start_id == "base" and based.start_leg is not None and sorted(based.order) == ["a", "b", "c", "d"]
    assert len(based.legs) == 3


def test_split_days_balances():
    m = DistanceMatrix(estimate_matrix(PTS), "estimate")
    plan = plan_route(m, ["a", "b", "c", "d"])
    visit = [60] * 4
    for k in (1, 2, 3, 4):
        r = split_days(plan, visit, k)
        assert len(r) == k and r[0][0] == 0 and r[-1][1] == 4
        assert all(r[i][1] == r[i + 1][0] for i in range(len(r) - 1))
    assert len(split_days(plan, visit, 9)) == 4  # не больше, чем мест


def test_matrix_file_and_stale_detection():
    with tempfile.TemporaryDirectory() as t:
        path = pathlib.Path(t) / "d.json"
        ids = list(PTS)
        est = estimate_matrix(PTS)
        path.write_text(json.dumps({"source": "osrm", "coords_hash": coords_hash(PTS), "ids": ids,
                                    "dist_m": [[est[a][b] for b in ids] for a in ids]}))
        assert load_matrix(path, PTS).source == "osrm"
        moved = dict(PTS, a=(50.0, 41.0))
        assert load_matrix(path, moved).source == "estimate"      # координаты изменились
        assert load_matrix(pathlib.Path(t) / "none.json", PTS).source == "estimate"  # файла нет


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
