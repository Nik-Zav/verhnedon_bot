"""Тексты сообщений и ссылки на карты."""
from __future__ import annotations

from html import escape as esc

from routing import Plan

WEEKDAYS_GEN = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]

WEEKDAYS_ACC = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]

WELCOME = (
    "👋 <b>Добро пожаловать на Верхний Дон!</b>\n\n"
    "Я расскажу о достопримечательностях Верхнедонского района Ростовской области: "
    "меловых пещерах, подземном монастыре, микро-пустыне, ледяном роднике и других местах.\n\n"
    "Что умею:\n"
    "📚 показать список мест и подробности о каждом;\n"
    "⚡ предложить готовые маршруты на полдня, день или несколько дней;\n"
    "🗺 построить кратчайший маршрут по выбранным вами местам;\n"
    "🎲 удивить случайным местом.\n\n"
    "Геолокация не нужна: стартовую точку вы выбираете кнопкой."
)

HELP = (
    "<b>Как пользоваться</b>\n\n"
    "1. «⚡ Готовые маршруты» — быстрый путь: выберите подборку и сразу получите план.\n"
    "2. «📚 Достопримечательности» — читайте о местах и добавляйте их в маршрут кнопкой ➕.\n"
    "3. «🗺 Мой маршрут» — отметьте места и нажмите «🚀 Построить маршрут».\n"
    "4. В готовом маршруте можно выбрать старт (из Казанской или с любого выбранного места) "
    "и разбить маршрут на 2–3 дня.\n\n"
    "Район большой (около 2670 км²), многие места разделяют десятки километров. "
    "Поэтому маршрут делится на пешие блоки, а между ними бот показывает переезды на машине.\n\n"
    "Команды: /start, /list, /route, /help"
)


def fmt_dist(m: float) -> str:
    return f"{round(m, -1):.0f} м" if m < 1000 else f"{m / 1000:.1f} км".replace(".", ",")


def fmt_min(minutes: float) -> str:
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} мин"
    h, m = divmod(minutes, 60)
    return f"{h} ч {m:02d} мин" if m else f"{h} ч"


def precision_note(attractions: list[dict]) -> str | None:
    if any(a.get("precision") in ("approx", "settlement") for a in attractions):
        return (
            "ℹ️ Для части мест точка на карте — ориентир по ближайшему населённому пункту. "
            "Ближе к месту ищите указатели и спрашивайте местных."
        )
    return None


def card_text(a: dict, categories: dict[str, str]) -> str:
    cat = categories.get(a.get("category", ""), "")
    lines = [f"{a['emoji']} <b>{esc(a['title'])}</b>"]
    sub = esc(a["settlement"]) + (f" · {esc(cat)}" if cat else "")
    lines += [f"<i>{sub}</i>", "", esc(a["description"]), ""]
    if a.get("address"):
        lines.append(f"📍 {esc(a['address'])}")
    if a.get("hours"):
        lines.append(f"🕒 {esc(a['hours'])}")
    if a.get("price"):
        lines.append(f"🎟 {esc(a['price'])}")
    if a.get("contacts"):
        lines.append(f"📞 {esc(a['contacts'])}")
    lines.append(f"⏱ Обычно на осмотр уходит около {fmt_min(a['visit_minutes'])}")
    if a.get("tips"):
        lines.append(f"💡 {esc(a['tips'])}")
    return "\n".join(lines)


def plan_screen_text(selected: list[dict], total: int) -> str:
    if not selected:
        return (
            "🗺 <b>Мой маршрут</b>\n\nПока ничего не выбрано. Отметьте места ниже "
            "или возьмите готовую подборку ⚡."
        )
    visit = sum(a["visit_minutes"] for a in selected)
    names = "\n".join(f"• {a['emoji']} {esc(a['title'])}" for a in selected)
    return (
        f"🗺 <b>Мой маршрут</b>\nВыбрано: {len(selected)} из {total}\n\n{names}\n\n"
        f"⏱ На осмотр: около {fmt_min(visit)}"
    )


def yandex_route(points: list[tuple[float, float]], mode: str) -> str:
    rtext = "~".join(f"{lat:.6f},{lon:.6f}" for lat, lon in points)
    return f"https://yandex.ru/maps/?rtext={rtext}&rtt={mode}"


def yandex_point(lat: float, lon: float) -> str:
    return f"https://yandex.ru/maps/?pt={lon:.6f},{lat:.6f}&z=15&l=map"


def _leg_line(leg) -> str:
    if leg.walkable:
        return f"   ↓ 🚶 {fmt_dist(leg.dist_m)} · {fmt_min(leg.minutes)} пешком"
    return f"   ↓ 🚗 {fmt_dist(leg.dist_m)} · ~{fmt_min(leg.minutes)} на авто (пешком далеко)"


def totals(ordered: list[dict], legs: list) -> dict:
    walk = [l for l in legs if l.walkable]
    car = [l for l in legs if not l.walkable]
    t = {
        "walk_m": sum(l.dist_m for l in walk), "walk_min": sum(l.minutes for l in walk),
        "car_m": sum(l.dist_m for l in car), "car_min": sum(l.minutes for l in car),
        "visit": sum(a["visit_minutes"] for a in ordered),
    }
    t["total"] = t["walk_min"] + t["car_min"] + t["visit"]
    return t


def totals_lines(t: dict) -> list[str]:
    out = []
    if t["walk_m"] or not t["car_m"]:
        out.append(f"🚶 Пешком: {fmt_dist(t['walk_m'])}, около {fmt_min(t['walk_min'])}")
    if t["car_m"]:
        out.append(f"🚗 Переезды: {fmt_dist(t['car_m'])}, около {fmt_min(t['car_min'])} на авто")
    out.append(f"⏱ Всего с осмотром: около {fmt_min(t['total'])}")
    return out


def summary_line(ordered: list[dict], plan) -> str:
    t = totals(ordered, plan.all_legs)
    return f"📏 {fmt_dist(t['walk_m'] + t['car_m'])} · ⏱ около {fmt_min(t['total'])}"


def stops_lines(ordered: list[dict], legs: list, first_no: int = 1) -> list[str]:
    """Места по порядку, разбитые на пешие блоки по «переездам»."""
    out, block = [], 0
    for idx, a in enumerate(ordered):
        if idx == 0 or not legs[idx - 1].walkable:
            block += 1
            out.append(f"\n<b>Блок {block} · {esc(a['settlement'])}</b>")
        out.append(f"{first_no + idx}. {a['emoji']} <b>{esc(a['title'])}</b> · осмотр ~{fmt_min(a['visit_minutes'])}")
        if idx < len(legs):
            out.append(_leg_line(legs[idx]))
    return out


def _notes(ordered: list[dict], has_car: bool, source: str, weekday: int | None, days_mode: bool = False) -> list[str]:
    notes = []
    if has_car:
        notes.append(
            "Между блоками слишком далеко для пешей прогулки — выберите транспорт "
            "или разнесите блоки на разные дни."
        )
    for a in ordered:
        closed = a.get("closed_days", [])
        if not closed:
            continue
        if days_mode or weekday is None:
            names = ", ".join(WEEKDAYS_ACC[d] for d in closed)
            notes.append(f"⚠️ «{esc(a['title'])}» не работает {names}.")
        elif weekday in closed:
            notes.append(f"⚠️ Сегодня ({WEEKDAYS_GEN[weekday]}) «{esc(a['title'])}» закрыт.")
    pn = precision_note(ordered)
    if pn:
        notes.append(pn)
    if source == "estimate":
        notes.append("Расстояния примерные (оценка по прямой): реальные дороги могут отличаться.")
    return ([""] + notes) if notes else []


def render_single(a: dict, plan, start_title: str | None, weekday: int | None) -> str:
    out = [f"📍 <b>{a['emoji']} {esc(a['title'])}</b>", f"<i>{esc(a['settlement'])}</i>", ""]
    if start_title and plan.start_leg:
        out.append(f"🏁 От точки «{esc(start_title)}»:")
        out.append(_leg_line(plan.start_leg).replace("   ↓ ", "   "))
    out.append(f"⏱ Осмотр: около {fmt_min(a['visit_minutes'])}")
    out += _notes([a], False, plan.source, weekday)
    out += ["", "Добавьте ещё места, чтобы получить настоящий маршрут 🙂"]
    return "\n".join(out)


def render_route(ordered: list[dict], plan, start_title: str | None, weekday: int | None, title: str = "Ваш маршрут") -> str:
    out = [f"🗺 <b>{esc(title)}</b>"]
    if start_title:
        out += ["", f"🏁 Старт: {esc(start_title)}", _leg_line(plan.start_leg)]
    out += stops_lines(ordered, plan.legs)
    t = totals(ordered, plan.all_legs)
    out += ["", "<b>Итого</b>"] + totals_lines(t)
    out += _notes(ordered, t["car_m"] > 0, plan.source, weekday)
    return "\n".join(out)


def _days_word(n: int) -> str:
    return "1 день" if n == 1 else f"{n} дня" if n < 5 else f"{n} дней"


def render_days(ordered: list[dict], plan, ranges: list[tuple[int, int]], title: str | None = None) -> str:
    head = esc(title) if title else f"Маршрут · {_days_word(len(ranges))}"
    out = [f"🗺 <b>{head}</b>"]
    for d, (i, j) in enumerate(ranges, 1):
        day, legs = ordered[i:j], plan.legs[i:j - 1]
        t = totals(day, legs)
        out += ["", f"📅 <b>День {d}</b> · около {fmt_min(t['total'])}"] + stops_lines(day, legs, i + 1)
        if t["car_m"]:
            out.append(f"   🚗 за день на авто: {fmt_dist(t['car_m'])}")
    out += _notes(ordered, False, plan.source, None, days_mode=True)
    out += ["", "Каждый день начинайте с первой точки дня."]
    return "\n".join(out)


def build_links(ordered: list[dict], plan, start_xy: tuple[float, float] | None) -> list[tuple[str, str]]:
    """Ссылки Яндекс.Карт: пеший маршрут для каждого блока и переезды между ними."""
    nodes = []  # (lat, lon, title, is_start)
    if start_xy:
        nodes.append((start_xy[0], start_xy[1], "старта", True))
    nodes += [(a["lat"], a["lon"], a["title"], False) for a in ordered]
    legs = plan.all_legs

    groups = [[nodes[0]]]
    for k, leg in enumerate(legs):
        if leg.walkable:
            groups[-1].append(nodes[k + 1])
        else:
            groups.append([nodes[k + 1]])

    links: list[tuple[str, str]] = []
    block = 0
    for g_i, g in enumerate(groups):
        if g_i > 0:
            prev, cur = groups[g_i - 1][-1], g[0]
            links.append((f"🚗 Переезд → {_short(cur[2])}",
                          yandex_route([(prev[0], prev[1]), (cur[0], cur[1])], "auto")))
        if len(g) >= 2:
            block += 1
            links.append((f"🚶 Блок {block} на карте", yandex_route([(p[0], p[1]) for p in g], "pd")))
        elif not g[0][3]:
            block += 1
            label = "📍 Открыть на карте" if len(nodes) == 1 else f"📍 Блок {block} на карте"
            links.append((label, yandex_point(g[0][0], g[0][1])))
    return links


def build_day_links(ordered: list[dict], ranges: list[tuple[int, int]]) -> list[tuple[str, str]]:
    links = []
    for d, (i, j) in enumerate(ranges, 1):
        pts = [(a["lat"], a["lon"]) for a in ordered[i:j]]
        url = yandex_route(pts, "auto") if len(pts) >= 2 else yandex_point(*pts[0])
        links.append((f"📅 День {d} на карте", url))
    return links


def _short(title: str, n: int = 24) -> str:
    return title if len(title) <= n else title[: n - 1] + "…"
