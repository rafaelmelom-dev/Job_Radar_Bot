from abc import ABC, abstractmethod

from app.domain.entities.subscription import SearchSubscription


class SubscriptionRepository(ABC):
    @abstractmethod
    async def create(self, subscription: SearchSubscription) -> SearchSubscription:
        pass

    @abstractmethod
    async def get_active_subscriptions(self) -> list[SearchSubscription]:
        pass

    @abstractmethod
    async def get_active_subscriptions_by_id(self, chat_id: int) -> list[SearchSubscription]:
        pass

    @abstractmethod
    async def delete_all_by_id(self, chat_id: int) -> None:
        pass

    @abstractmethod
    async def delete_by_id(self, chat_id: int, subscription_id: int) -> bool:
        pass

    @abstractmethod
    async def get_by_id(
        self, chat_id: int, subscription_id: int
    ) -> SearchSubscription | None:
        pass

    @abstractmethod
    async def deactivate_expired(self) -> None:
        pass
