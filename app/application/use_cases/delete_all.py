import logging

from app.domain.repositories.subscription_repository import SubscriptionRepository

logger = logging.getLogger(__name__)


class DeleteAllUseCase:
    def __init__(
        self,
        subscription_repo: SubscriptionRepository,
    ):
        self.subscription_repo = subscription_repo

    async def execute(self, chat_id: int):
        try:
            await self.subscription_repo.delete_all_by_id(chat_id)
        except Exception:
            logger.exception("Erro ao deletar inscrições do chat %s", chat_id)
            raise

