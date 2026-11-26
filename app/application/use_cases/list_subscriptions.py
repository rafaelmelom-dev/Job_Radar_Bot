import logging

from app.domain.repositories.subscription_repository import SubscriptionRepository
from app.infrastructure.telegram.bot_service import TelegramNotificationService

logger = logging.getLogger(__name__)


class ListSubscriptionsUseCase:
    def __init__(
        self,
        subscription_repo: SubscriptionRepository,
        notification_service: TelegramNotificationService
    ):
        self.subscription_repo = subscription_repo
        self.notification_service = notification_service

    async def execute(self, chat_id: int):
        try:
            subs = await self.subscription_repo.get_active_subscriptions_by_id(chat_id)
        except Exception:  # noqa: BLE001 - report and recover at the use-case boundary
            logger.error(f"Erro ao ler as incrições para {chat_id}")
            
        try:
            await self.notification_service.send_subscriptions(chat_id, subs)
        except Exception:  # noqa: BLE001 - notification failure is intentionally non-fatal
            logger.error(
                f"Erro ao enviar as inscrições para chat {chat_id}"
            )
