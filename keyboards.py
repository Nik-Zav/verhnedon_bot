"""Клавиатуры бота."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

MENU_LIST = "📚 Достопримечательности"
MENU_ROUTE = "🗺 Мой маршрут"
MENU_READY = "⚡ Готовые маршруты"
MENU_RANDOM = "🎲 Удиви меня"
MENU_HELP = "ℹ️ Помощь"

PAGE_SIZE = 5


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=MENU_READY), KeyboardButton(text=MENU_LIST)],
            [KeyboardButton(text=MENU_ROUTE), KeyboardButton(text=MENU_RANDOM)],
            [KeyboardButton(text=MENU_HELP)],
        ],
        resize_keyboard=True,
    )


def pages_count(total: int) -> int:
    return max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)


def list_kb(items: list[dict], page: int, selected_count: int) -> InlineKeyboardMarkup:
    pages = pages_count(len(items))
    page = max(0, min(page, pages - 1))
    chunk = items[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    rows = [
        [InlineKeyboardButton(text=f"{a['emoji']} {a['title']}", callback_data=f"card:{a['id']}:{page}")]
        for a in chunk
    ]
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="◀️", callback_data=f"list:{page - 1}"))
        nav.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="noop"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton(text="▶️", callback_data=f"list:{page + 1}"))
        rows.append(nav)
    label = f"🗺 Мой маршрут ({selected_count})" if selected_count else "🗺 Составить маршрут"
    rows.append([InlineKeyboardButton(text=label, callback_data="plan")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def card_kb(item: dict, page: int, is_selected: bool, selected_count: int) -> InlineKeyboardMarkup:
    item_id = item["id"]
    map_url = f"https://yandex.ru/maps/?pt={item['lon']:.6f},{item['lat']:.6f}&z=15&l=map"
    toggle = "➖ Убрать из маршрута" if is_selected else "➕ Добавить в маршрут"
    plan_label = f"🗺 Мой маршрут ({selected_count})" if selected_count else "🗺 Мой маршрут"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=toggle, callback_data=f"tog:{item_id}:c:{page}")],
        [InlineKeyboardButton(text="📍 Показать на карте", url=map_url)],
        [
            InlineKeyboardButton(text="◀️ К списку", callback_data=f"list:{page}"),
            InlineKeyboardButton(text=plan_label, callback_data="plan"),
        ],
    ])


def plan_kb(items: list[dict], selected: list[str]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{'✅' if a['id'] in selected else '⬜'} {a['title']}",
            callback_data=f"tog:{a['id']}:p",
        )]
        for a in items
    ]
    if selected:
        rows.append([InlineKeyboardButton(text=f"🚀 Построить маршрут ({len(selected)})", callback_data="go")])
    rows.append([
        InlineKeyboardButton(text="⚡ Готовые", callback_data="presets"),
        InlineKeyboardButton(text="✅ Выбрать всё", callback_data="all"),
        InlineKeyboardButton(text="🧹 Сбросить", callback_data="clear"),
    ])
    rows.append([InlineKeyboardButton(text="📚 К списку", callback_data="list:0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def presets_kb(presets: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{p['emoji']} {p['title']}", callback_data=f"pr:{p['id']}")]
        for p in presets
    ]
    rows.append([InlineKeyboardButton(text="🗺 Составить свой маршрут", callback_data="plan")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def preset_view_kb(links: list[tuple[str, str]], preset_id: str) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=t, url=u)] for t, u in links]
    rows.append([InlineKeyboardButton(text="➕ Взять за основу и изменить", callback_data=f"use:{preset_id}")])
    rows.append([InlineKeyboardButton(text="◀️ К готовым маршрутам", callback_data="presets")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _tok(start: str | None) -> str:
    return start or "-"


def route_kb(links: list[tuple[str, str]], start: str | None, days: int, n_stops: int) -> InlineKeyboardMarkup:
    """Состояние маршрута зашито в callback_data (rt:<старт>:<дни>) — бот ничего не хранит."""
    rows = [[InlineKeyboardButton(text=t, url=u)] for t, u in links]
    ctl = [InlineKeyboardButton(text="🏁 Старт", callback_data=f"sm:{_tok(start)}:{days}")]
    if n_stops >= 2:
        ctl.append(InlineKeyboardButton(text="📅 Разбить на дни", callback_data=f"dm:{_tok(start)}:{days}"))
    rows.append(ctl)
    rows.append([InlineKeyboardButton(text="✏️ Изменить выбор", callback_data="plan")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def start_menu_kb(bases: list[dict], stops: list[dict], days: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="🧭 Оптимально (решит бот)", callback_data=f"rt:-:{days}")]]
    rows += [[InlineKeyboardButton(text=f"🏠 Из: {b['short']}", callback_data=f"rt:{b['id']}:{days}")] for b in bases]
    if len(stops) >= 2:
        rows += [
            [InlineKeyboardButton(text=f"🏁 С места: {a['title']}", callback_data=f"rt:{a['id']}:{days}")]
            for a in stops
        ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def days_menu_kb(start: str | None, n_stops: int) -> InlineKeyboardMarkup:
    labels = {1: "1 день", 2: "2 дня", 3: "3 дня"}
    row = [
        InlineKeyboardButton(text=f"📅 {labels[k]}", callback_data=f"rt:{_tok(start)}:{k}")
        for k in range(1, min(3, n_stops) + 1)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row])
