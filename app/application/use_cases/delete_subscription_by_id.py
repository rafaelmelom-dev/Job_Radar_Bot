import logging

from app.domain.entities.subscription import SearchSubscription
from app.domain.repositories.subscription_repository import SubscriptionRepository

logger = logging.getLogger(__name__)


class DeleteSubscriptionByIdUseCase:
    def __init__(self, subscription_repo: SubscriptionRepository):
        self.subscription_repo = subscription_repo

    async def get_owned_subscription(
        self, chat_id: int, subscription_id: int
    ) -> SearchSubscription | None:
        return await self.subscription_repo.get_by_id(
            chat_id=chat_id, subscription_id=subscription_id
        )

    async def execute(self, chat_id: int, subscription_id: int) -> bool:
        try:
            return await self.subscription_repo.delete_by_id(
                chat_id=chat_id, subscription_id=subscription_id
            )
        except Exception:
            logger.exception(
                "Erro ao deletar inscrição %s do chat %s", subscription_id, chat_id
            )
            raise
