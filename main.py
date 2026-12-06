"""Телеграм-бот «Верхний Дон»: достопримечательности и пешие маршруты."""
from __future__ import annotations

import asyncio
import logging
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message
from dotenv import load_dotenv

import keyboards as kb
import texts
from routing import load_matrix, plan_route, split_days
from storage import Catalog, UserStore

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")

catalog = Catalog(BASE / "data" / "attractions.json")
store = UserStore(BASE / "data" / "user_state.json")
matrix = load_matrix(BASE / "data" / "distances.json", catalog.points)  # расстояния считаются заранее, без сети

router = Router()
log = logging.getLogger("bot")
MSK = timezone(timedelta(hours=3))


# ---------- вспомогательное ----------

async def show(target: Message | CallbackQuery, text: str, markup=None, toast: str | None = None) -> None:
    """Для кнопок редактирует сообщение, для текста — отправляет новое."""
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as e:
            if "not modified" not in str(e):
                await target.message.answer(text, reply_markup=markup)
        await target.answer(toast)
    else:
        await target.answer(text, reply_markup=markup)


def selected_items(uid: int) -> list[dict]:
    return [catalog.by_id[i] for i in store.get(uid) if i in catalog.by_id]


async def show_list(target, uid: int, page: int = 0) -> None:
    text = "📚 <b>Верхний Дон: что посмотреть</b>\nВыберите место, чтобы узнать подробности."
    await show(target, text, kb.list_kb(catalog.items, page, len(store.get(uid))))


async def show_card(target, uid: int, item_id: str, page: int = 0, toast: str | None = None) -> None:
    a = catalog.by_id[item_id]
    chosen = item_id in store.get(uid)
    await show(
        target,
        texts.card_text(a, catalog.categories),
        kb.card_kb(a, page, chosen, len(store.get(uid))),
        toast,
    )


async def show_plan(target, uid: int) -> None:
    sel = store.get(uid)
    text = texts.plan_screen_text(selected_items(uid), len(catalog.items))
    await show(target, text, kb.plan_kb(catalog.items, sel))


# ---------- команды и меню ----------

@router.message(CommandStart())
async def cmd_start(m: Message) -> None:
    await m.answer(texts.WELCOME, reply_markup=kb.main_menu())
    await show_list(m, m.from_user.id)


@router.message(Command("help"))
@router.message(F.text == kb.MENU_HELP)
async def cmd_help(m: Message) -> None:
    await m.answer(texts.HELP, reply_markup=kb.main_menu())


@router.message(Command("list"))
@router.message(F.text == kb.MENU_LIST)
async def cmd_list(m: Message) -> None:
    await show_list(m, m.from_user.id)


@router.message(Command("route"))
@router.message(F.text == kb.MENU_ROUTE)
async def cmd_route(m: Message) -> None:
    await show_plan(m, m.from_user.id)


@router.message(F.text == kb.MENU_READY)
async def cmd_ready(m: Message) -> None:
    await show_presets(m)


@router.message(F.text == kb.MENU_RANDOM)
async def cmd_random(m: Message) -> None:
    a = random.choice(catalog.items)
    await m.answer("🎲 Сегодня вам выпало:")
    await show_card(m, m.from_user.id, a["id"], 0)


# ---------- кнопки списка и карточек ----------

@router.callback_query(F.data == "noop")
async def cb_noop(c: CallbackQuery) -> None:
    await c.answer()


@router.callback_query(F.data.startswith("list:"))
async def cb_list(c: CallbackQuery) -> None:
    await show_list(c, c.from_user.id, int(c.data.split(":")[1]))


@router.callback_query(F.data.startswith("card:"))
async def cb_card(c: CallbackQuery) -> None:
    _, item_id, page = c.data.split(":")
    if item_id not in catalog.by_id:
        return await c.answer("Место не найдено", show_alert=True)
    await show_card(c, c.from_user.id, item_id, int(page))


@router.callback_query(F.data.startswith("tog:"))
async def cb_toggle(c: CallbackQuery) -> None:
    parts = c.data.split(":")
    item_id, ctx = parts[1], parts[2]
    if item_id not in catalog.by_id:
        return await c.answer("Место не найдено", show_alert=True)
    chosen = store.toggle(c.from_user.id, item_id)
    if ctx == "c":
        await show_card(c, c.from_user.id, item_id, int(parts[3]),
                        "Добавлено в маршрут ✅" if chosen else "Убрано из маршрута")
    else:
        await show_plan(c, c.from_user.id)


# ---------- экран маршрута ----------

@router.callback_query(F.data == "plan")
async def cb_plan(c: CallbackQuery) -> None:
    await show_plan(c, c.from_user.id)


@router.callback_query(F.data == "all")
async def cb_all(c: CallbackQuery) -> None:
    store.set(c.from_user.id, [a["id"] for a in catalog.items])
    await show_plan(c, c.from_user.id)


@router.callback_query(F.data == "clear")
async def cb_clear(c: CallbackQuery) -> None:
    store.clear(c.from_user.id)
    await show_plan(c, c.from_user.id)


# ---------- маршруты (без геолокации и без сети) ----------

def compose(ids: list[str], start: str | None, days: int, title: str | None = None):
    """Строит маршрут из заранее посчитанной матрицы расстояний.
    Возвращает (текст, ссылки на карты, число мест, нормализованный старт, число дней)."""
    ids = [i for i in ids if i in catalog.by_id]
    if start not in catalog.base_by_id and start not in ids:
        start = None
    plan = plan_route(matrix, ids, start)
    ordered = [catalog.by_id[i] for i in plan.order]
    base = catalog.base_by_id.get(plan.start_id) if plan.start_id else None
    start_xy = (base["lat"], base["lon"]) if base else None
    start_title = base["title"] if base else None
    weekday = datetime.now(MSK).weekday()

    ranges = split_days(plan, [a["visit_minutes"] for a in ordered], days) if days > 1 else []
    if len(ordered) == 1:
        text = texts.render_single(ordered[0], plan, start_title, weekday)
        links = texts.build_links(ordered, plan, start_xy)
    elif len(ranges) > 1:
        text = texts.render_days(ordered, plan, ranges, title)
        links = texts.build_day_links(ordered, ranges)
    else:
        text = texts.render_route(ordered, plan, start_title, weekday, title or "Ваш маршрут")
        links = texts.build_links(ordered, plan, start_xy)
    return text, links, len(ordered), start, max(1, len(ranges))


async def show_route(c: CallbackQuery, start: str | None, days: int) -> None:
    uid = c.from_user.id
    ids = store.get(uid)
    if not ids:
        return await c.answer("Сначала выберите хотя бы одно место", show_alert=True)
    text, links, n, start, days = compose(ids, start, days)
    await show(c, text, kb.route_kb(links, start, days, n))


def _parse_rt(data: str) -> tuple[str | None, int]:
    _, start, days = data.split(":")
    return (None if start == "-" else start), int(days)


@router.callback_query(F.data == "go")
async def cb_go(c: CallbackQuery) -> None:
    await show_route(c, None, 1)


@router.callback_query(F.data.startswith("rt:"))
async def cb_route(c: CallbackQuery) -> None:
    start, days = _parse_rt(c.data)
    await show_route(c, start, days)


@router.callback_query(F.data.startswith("sm:"))
async def cb_start_menu(c: CallbackQuery) -> None:
    _, days = _parse_rt(c.data)
    stops = selected_items(c.from_user.id)
    await show(
        c,
        "🏁 <b>Откуда начнём?</b>\nГеолокация не нужна — выберите стартовую точку.",
        kb.start_menu_kb(catalog.bases, stops, days),
    )


@router.callback_query(F.data.startswith("dm:"))
async def cb_days_menu(c: CallbackQuery) -> None:
    start, _ = _parse_rt(c.data)
    n = len(selected_items(c.from_user.id))
    await show(
        c,
        "📅 <b>На сколько дней разбить маршрут?</b>\nЯ распределю места так, чтобы дни получились "
        "примерно равными по времени.",
        kb.days_menu_kb(start, n),
    )


# ---------- готовые маршруты ----------

def _preset(pid: str) -> dict | None:
    return next((p for p in catalog.presets if p["id"] == pid), None)


async def show_presets(target) -> None:
    lines = []
    for p in catalog.presets:
        plan = plan_route(matrix, p["items"], p.get("start"))
        ordered = [catalog.by_id[i] for i in plan.order]
        days = f" · {p['days']} дн." if p.get("days", 1) > 1 else ""
        lines.append(
            f"{p['emoji']} <b>{texts.esc(p['title'])}</b>\n{texts.esc(p['description'])}\n"
            f"{texts.summary_line(ordered, plan)}{days}"
        )
    await show(
        target,
        "⚡ <b>Готовые маршруты</b>\nВыберите — план уже посчитан, ничего вводить не нужно.\n\n"
        + "\n\n".join(lines),
        kb.presets_kb(catalog.presets),
    )


@router.callback_query(F.data == "presets")
async def cb_presets(c: CallbackQuery) -> None:
    await show_presets(c)


@router.callback_query(F.data.startswith("pr:"))
async def cb_preset(c: CallbackQuery) -> None:
    p = _preset(c.data.split(":")[1])
    if not p:
        return await c.answer("Маршрут не найден", show_alert=True)
    text, links, *_ = compose(p["items"], p.get("start"), p.get("days", 1), p["title"])
    await show(c, f"{p['emoji']} {text}", kb.preset_view_kb(links, p["id"]))


@router.callback_query(F.data.startswith("use:"))
async def cb_use(c: CallbackQuery) -> None:
    p = _preset(c.data.split(":")[1])
    if not p:
        return await c.answer("Маршрут не найден", show_alert=True)
    store.set(c.from_user.id, p["items"])
    await show_plan(c, c.from_user.id)

from aiohttp import web


async def start_health_server() -> None:
    """Мини-сайт для «будильника». Включается, только если платформа задала PORT."""
    port = int(os.getenv("PORT", "0"))
    if not port:
        return

    async def health(request):
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise SystemExit("Укажите BOT_TOKEN в файле .env (см. .env.example)")
    proxy = os.getenv("BOT_PROXY")  # например http://user:pass@host:port или socks5://host:port
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(
        token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )
    dp = Dispatcher()
    dp.include_router(router)
    await bot.delete_webhook(drop_pending_updates=True)
    if matrix.source != "osrm":
        log.warning("Расстояния — приблизительные (по прямой). Запустите: python tools/geocode.py && python tools/build_distances.py")
    log.info("Бот запущен, мест в каталоге: %d, прокси: %s", len(catalog.items), "да" if proxy else "нет")
    await start_health_server()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
