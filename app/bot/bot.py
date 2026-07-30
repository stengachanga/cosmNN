"""Telegram-бот заявок на приём на дому.

Принципиально: данные пациентов НИКУДА не записываются — состояние диалога
живёт в памяти процесса (MemoryStorage) только на время оформления заявки,
подтверждённая заявка пересылается врачу сообщением в Telegram.
"""

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.config import settings
from app.services_catalog import SERVICES, get_service

router = Router()


class BookingForm(StatesGroup):
    service = State()
    time_wish = State()
    district = State()
    confirm = State()


GREETING = (
    "Здравствуйте! Я бот записи к врачу-косметологу "
    "<b>Таболиной Александре Андреевне</b> (Нижний Новгород).\n\n"
    "Приём проводится <b>у вас на дому</b>: вы оставляете заявку, врач связывается "
    "с вами в Telegram, и вы вместе договариваетесь о дате, времени и адресе визита.\n\n"
    "Ваши данные не сохраняются ни в какой базе — заявка уходит врачу личным сообщением."
)


def _main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Оставить заявку на приём", callback_data="book")],
            [InlineKeyboardButton(text="Услуги", callback_data="services")],
        ]
    )


def _services_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=s.title, callback_data=f"svc:{s.slug}")] for s in SERVICES
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()  # прерванное оформление — временное состояние удаляется
    args = (message.text or "").split(maxsplit=1)
    payload = args[1] if len(args) > 1 else ""
    await message.answer(GREETING, reply_markup=_main_keyboard(), parse_mode="HTML")
    # Deep-link с сайта: start=booking_<slug> сразу открывает заявку по услуге
    if payload.startswith("booking"):
        slug = payload.removeprefix("booking").strip("_")
        service = get_service(slug) if slug else None
        if service:
            await state.set_state(BookingForm.time_wish)
            await state.update_data(service=service.title)
            await message.answer(
                f"Вы выбрали: <b>{service.title}</b>.\n\n"
                "Когда вам удобно принять врача? Напишите в свободной форме "
                "(например: «в будни после 18:00» или «в субботу днём»).",
                parse_mode="HTML",
            )
        else:
            await start_booking_flow(message, state)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Оформление заявки отменено.", reply_markup=_main_keyboard())


@router.message(Command("id"))
async def cmd_id(message: Message):
    """Служебная команда: числовой chat_id для настройки DOCTOR_CHAT_ID в .env."""
    await message.answer(f"Ваш chat_id: <code>{message.chat.id}</code>", parse_mode="HTML")


@router.callback_query(F.data == "services")
async def show_services(callback: CallbackQuery):
    lines = [f"<b>{s.title}</b> — {s.short}" for s in SERVICES]
    await callback.message.answer(
        "Услуги по косметологии лица:\n\n" + "\n\n".join(lines) + "\n\nВыберите услугу, чтобы оставить заявку:",
        reply_markup=_services_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


async def start_booking_flow(message: Message, state: FSMContext):
    await state.set_state(BookingForm.service)
    await message.answer("Выберите услугу:", reply_markup=_services_keyboard())


@router.callback_query(F.data == "book")
async def cb_book(callback: CallbackQuery, state: FSMContext):
    await start_booking_flow(callback.message, state)
    await callback.answer()


@router.callback_query(F.data.startswith("svc:"))
async def cb_service_chosen(callback: CallbackQuery, state: FSMContext):
    slug = callback.data.split(":", 1)[1]
    service = get_service(slug)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    await state.set_state(BookingForm.time_wish)
    await state.update_data(service=service.title)
    await callback.message.answer(
        f"Вы выбрали: <b>{service.title}</b>.\n\n"
        "Когда вам удобно принять врача? Напишите в свободной форме "
        "(например: «в будни после 18:00» или «в субботу днём»).",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(BookingForm.time_wish)
async def time_wish(message: Message, state: FSMContext):
    await state.update_data(time_wish=(message.text or "").strip())
    await state.set_state(BookingForm.district)
    await message.answer(
        "В каком районе Нижнего Новгорода к вам приехать? "
        "(например: «Советский район, у метро Горьковская»)"
    )


@router.message(BookingForm.district)
async def district(message: Message, state: FSMContext):
    await state.update_data(district=(message.text or "").strip())
    data = await state.get_data()
    summary = (
        "Проверьте заявку:\n\n"
        f"Услуга: <b>{data['service']}</b>\n"
        f"Удобное время: <b>{data['time_wish']}</b>\n"
        f"Район выезда: <b>{data['district']}</b>\n\n"
        "Отправить врачу?"
    )
    await state.set_state(BookingForm.confirm)
    await message.answer(
        summary,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="Отправить", callback_data="confirm"),
                    InlineKeyboardButton(text="Изменить", callback_data="book"),
                    InlineKeyboardButton(text="Отменить", callback_data="cancel"),
                ]
            ]
        ),
    )


@router.callback_query(F.data == "cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Оформление заявки отменено.", reply_markup=_main_keyboard())
    await callback.answer()


@router.callback_query(BookingForm.confirm, F.data == "confirm")
async def cb_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()  # заявка передана — временное состояние очищается

    user = callback.from_user
    contact = f"@{user.username}" if user.username else f'<a href="tg://user?id={user.id}">написать пациенту</a>'
    doctor_message = (
        "Новая заявка на приём на дому\n\n"
        f"Услуга: <b>{data['service']}</b>\n"
        f"Удобное время: <b>{data['time_wish']}</b>\n"
        f"Район выезда: <b>{data['district']}</b>\n\n"
        f"Связаться с пациентом: {contact}"
    )
    if settings.doctor_chat_id:
        await callback.bot.send_message(
            settings.doctor_chat_id, doctor_message, parse_mode="HTML"
        )
        await callback.message.answer(
            "Заявка отправлена врачу. Александра Андреевна свяжется с вами в Telegram, "
            "чтобы договориться о дате, времени и адресе визита."
        )
    else:
        await callback.message.answer(
            "Извините, приём заявок временно недоступен. Попробуйте позже или позвоните врачу."
        )
    await callback.answer()


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())  # только память процесса, без персистентности
    dp.include_router(router)
    return dp


def create_bot() -> Bot | None:
    if not settings.bot_token:
        return None
    return Bot(token=settings.bot_token)
