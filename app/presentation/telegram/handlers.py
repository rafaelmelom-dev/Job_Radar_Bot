from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

router = Router()


@router.message.outer_middleware()
async def clear_pending_state_on_command(handler, message: Message, data: dict):
    text = message.text or ""
    state = data.get("state")
    if text.startswith("/") and state is not None:
        await state.clear()
    return await handler(message, data)


class SearchStates(StatesGroup):
    waiting_for_role = State()
    waiting_for_duration = State()


class DeleteSubscriptionStates(StatesGroup):
    waiting_for_id = State()


def get_duration_keyboard(role: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="15 Dias", callback_data=f"dur:15:{role}"),
                InlineKeyboardButton(text="30 Dias", callback_data=f"dur:30:{role}"),
            ],
            [
                InlineKeyboardButton(text="45 Dias", callback_data=f"dur:45:{role}"),
                InlineKeyboardButton(text="60 Dias", callback_data=f"dur:60:{role}"),
            ],
        ]
    )


def get_deletion_confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Não", callback_data="delete_confirmation:no"
                ),
                InlineKeyboardButton(
                    text="Sim", callback_data="delete_confirmation:yes"
                ),
            ]
        ]
    )


def get_delete_by_id_confirmation_keyboard(
    subscription_id: int,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Não", callback_data=f"delete_by_id:{subscription_id}:no"
                ),
                InlineKeyboardButton(
                    text="Sim", callback_data=f"delete_by_id:{subscription_id}:yes"
                ),
            ]
        ]
    )


@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "👋 Olá! Bem-vindo ao *Radar de Vagas Pro*!\n\n"
        "Eu monitoro continuamente o mercado para você, buscando vagas, validando requisitos técnicos com StackOverflow, "
        "checando cultura/salário e indicando cursos gratuitos e pagos para você preencher os requisitos.\n\n"
        "Comandos disponíveis:\n"
        "/start - Exibir boas-vindas e a lista de comandos\n"
        "/buscar - Iniciar monitoramento de um cargo\n"
        "/inscricoes - Listar suas inscrições e seus IDs\n"
        "/excluir\\_por\\_id - Excluir uma inscrição pelo ID, após confirmação\n"
        "/excluir\\_todas - Excluir todas as suas inscrições, após confirmação",
        parse_mode="Markdown",
    )


@router.message(Command("buscar"))
async def cmd_search(message: Message, state: FSMContext):
    await state.set_state(SearchStates.waiting_for_role)
    await message.answer(
        "🔎 Qual cargo ou área você deseja monitorar?\n*(Exemplo: Desenvolvedor Python, Data Scientist, DevOps)*",
        parse_mode="Markdown",
    )


@router.message(SearchStates.waiting_for_role, ~F.text.startswith("/"))
async def process_role_input(message: Message, state: FSMContext):
    role = message.text.strip()
    await state.update_data(role=role)
    await state.set_state(SearchStates.waiting_for_duration)
    await message.answer(
        f"Ótimo! Por quanto tempo devo manter o radar ativo para *{role}*?",
        reply_markup=get_duration_keyboard(role),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("dur:"))
async def process_duration_selection(callback: CallbackQuery, state: FSMContext):
    _, days, role = callback.data.split(":")
    days = int(days)
    chat_id = callback.from_user.id

    from app.application.use_cases.subscribe_role import SubscribeRoleUseCase
    from app.infrastructure.database.session import AsyncSessionLocal
    from app.infrastructure.repositories.sql_job_repository import SqlJobRepository
    from app.infrastructure.repositories.sql_subscription_repository import (
        SqlSubscriptionRepository,
    )
    from app.infrastructure.scrapers.linkedin_scraper import LinkedInScraperService
    from app.infrastructure.services.enrichment_service import DataEnrichmentService
    from app.infrastructure.telegram.bot_service import TelegramNotificationService

    await callback.message.edit_text(
        f"⏳ *Ativando radar para '{role}' e buscando vagas disponíveis...*",
        parse_mode="Markdown",
    )

    async with AsyncSessionLocal() as session:
        sub_repo = SqlSubscriptionRepository(session)
        job_repo = SqlJobRepository(session)
        scraper = LinkedInScraperService()
        enrichment = DataEnrichmentService()
        notification = TelegramNotificationService(callback.bot)

        use_case = SubscribeRoleUseCase(
            sub_repo, job_repo, scraper, enrichment, notification
        )
        sub = await use_case.execute(chat_id=chat_id, role=role, days=days)

    await callback.message.answer(
        f"✅ *Radar Ativado com Sucesso!*\n\n"
        f"🎯 *Cargo:* {role}\n"
        f"⏱ *Vigência:* {days} dias (Até {sub.expires_at.strftime('%d/%m/%Y')})\n\n"
        f"As vagas encontradas no momento já foram enviadas acima! Novas oportunidades serão enviadas automaticamente.",
        parse_mode="Markdown",
    )
    await state.clear()


@router.message(Command("inscricoes"))
async def cmd_inscricoes(message: Message):
    chat_id = message.from_user.id

    from app.application.use_cases.list_subscriptions import ListSubscriptionsUseCase
    from app.infrastructure.database.session import AsyncSessionLocal
    from app.infrastructure.repositories.sql_subscription_repository import (
        SqlSubscriptionRepository,
    )
    from app.infrastructure.telegram.bot_service import TelegramNotificationService

    async with AsyncSessionLocal() as session:
        sub_repo = SqlSubscriptionRepository(session)
        notification = TelegramNotificationService(message.bot)

        use_case = ListSubscriptionsUseCase(sub_repo, notification)
        await use_case.execute(chat_id)

    await message.answer(
        "Use /excluir_por_id para excluir uma inscrição específica ou "
        "/excluir_todas para excluir todas as suas inscrições."
    )


@router.message(Command("excluir_todas"))
async def cmd_delete_all(message: Message, state: FSMContext):
    await message.answer(
        "Quer mesmo deletar todas as incrições ?",
        reply_markup=get_deletion_confirmation_keyboard(),
        parse_mode="Markdown",
    )


@router.message(Command("excluir_por_id"))
async def cmd_delete_by_id(message: Message, state: FSMContext):
    await state.set_state(DeleteSubscriptionStates.waiting_for_id)
    await message.answer("Qual é o ID da inscrição que você deseja excluir? (digite /inscricoes para ver as inscrições e seus id's)")


@router.message(DeleteSubscriptionStates.waiting_for_id, ~F.text.startswith("/"))
async def process_delete_by_id_input(message: Message, state: FSMContext):
    raw_subscription_id = (message.text or "").strip()
    if not raw_subscription_id.isdecimal() or int(raw_subscription_id) <= 0:
        await message.answer("O ID deve ser um número inteiro positivo. Tente novamente.")
        return

    subscription_id = int(raw_subscription_id)
    chat_id = message.from_user.id

    from app.application.use_cases.delete_subscription_by_id import (
        DeleteSubscriptionByIdUseCase,
    )
    from app.infrastructure.database.session import AsyncSessionLocal
    from app.infrastructure.repositories.sql_subscription_repository import (
        SqlSubscriptionRepository,
    )

    async with AsyncSessionLocal() as session:
        use_case = DeleteSubscriptionByIdUseCase(SqlSubscriptionRepository(session))
        subscription = await use_case.get_owned_subscription(
            chat_id=chat_id, subscription_id=subscription_id
        )

    await state.clear()
    if subscription is None:
        await message.answer("Essa inscrição não existe.")
        return

    await message.answer(
        f"Deseja mesmo excluir a inscrição #{subscription_id} "
        f"({subscription.role})?",
        reply_markup=get_delete_by_id_confirmation_keyboard(subscription_id),
    )


@router.callback_query(F.data.startswith("delete_by_id:"))
async def process_delete_by_id_confirmation(callback: CallbackQuery):
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or parts[2] not in {"yes", "no"}:
        await callback.answer("Ação inválida.", show_alert=True)
        return

    try:
        subscription_id = int(parts[1])
    except ValueError:
        await callback.answer("Ação inválida.", show_alert=True)
        return

    if subscription_id <= 0:
        await callback.answer("Ação inválida.", show_alert=True)
        return

    if parts[2] == "no":
        await callback.message.edit_text("Exclusão cancelada. Nenhuma inscrição foi removida.")
        await callback.answer()
        return

    from app.application.use_cases.delete_subscription_by_id import (
        DeleteSubscriptionByIdUseCase,
    )
    from app.infrastructure.database.session import AsyncSessionLocal
    from app.infrastructure.repositories.sql_subscription_repository import (
        SqlSubscriptionRepository,
    )

    async with AsyncSessionLocal() as session:
        use_case = DeleteSubscriptionByIdUseCase(SqlSubscriptionRepository(session))
        deleted = await use_case.execute(
            chat_id=callback.from_user.id, subscription_id=subscription_id
        )

    if deleted:
        await callback.message.edit_text("A inscrição foi excluída com sucesso.")
    else:
        await callback.message.edit_text("Essa inscrição não existe.")
    await callback.answer()


@router.callback_query(F.data.startswith("delete_confirmation:"))
async def process_delete_all(callback: CallbackQuery):
    chat_id = callback.from_user.id

    _, confirmation = callback.data.split(":")

    if confirmation == "no":
        await callback.message.edit_text("Nenhuma inscrição foi deletada.")
        return

    from app.application.use_cases.delete_all import DeleteAllUseCase
    from app.infrastructure.database.session import AsyncSessionLocal
    from app.infrastructure.repositories.sql_subscription_repository import (
        SqlSubscriptionRepository,
    )

    async with AsyncSessionLocal() as session:
        sub_repo = SqlSubscriptionRepository(session)

        use_case = DeleteAllUseCase(sub_repo)
        try:
            await use_case.execute(chat_id)
        except Exception as e:  # noqa: BLE001 - report failure to the user at the handler boundary
            print(e)
            await callback.message.edit_text(
                "Não conseguimos deletar todas as suas incrições"
            )
            return

    await callback.message.edit_text("Todas as incrições foram deletadas com sucesso")
