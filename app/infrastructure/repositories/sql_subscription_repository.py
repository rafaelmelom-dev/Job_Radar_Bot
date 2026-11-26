from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.subscription import SearchSubscription
from app.domain.repositories.subscription_repository import SubscriptionRepository
from app.infrastructure.database.models import NotificationLogModel, SubscriptionModel


class SqlSubscriptionRepository(SubscriptionRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, subscription: SearchSubscription) -> SearchSubscription:
        model = SubscriptionModel(
            telegram_chat_id=subscription.telegram_chat_id,
            role=subscription.role,
            duration_days=subscription.duration_days,
            is_active=True,
            created_at=subscription.created_at,
            expires_at=subscription.expires_at,
        )
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        subscription.id = model.id
        return subscription

    async def get_active_subscriptions(self) -> list[SearchSubscription]:
        stmt = select(SubscriptionModel).where(
            SubscriptionModel.is_active == True,
            SubscriptionModel.expires_at >= datetime.utcnow(),  # noqa: DTZ003 - DB timestamps are naive UTC
        )
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        return [
            SearchSubscription(
                id=m.id,
                telegram_chat_id=m.telegram_chat_id,
                role=m.role,
                duration_days=m.duration_days,
                is_active=m.is_active,
                created_at=m.created_at,
            )
            for m in models
        ]

    async def get_active_subscriptions_by_id(
        self, chat_id: int
    ) -> list[SearchSubscription]:
        stmt = select(SubscriptionModel).where(
            SubscriptionModel.is_active == True,
            SubscriptionModel.expires_at >= datetime.utcnow(),  # noqa: DTZ003 - DB timestamps are naive UTC
            SubscriptionModel.telegram_chat_id == chat_id,
        )
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        return [
            SearchSubscription(
                id=m.id,
                telegram_chat_id=m.telegram_chat_id,
                role=m.role,
                duration_days=m.duration_days,
                is_active=m.is_active,
                created_at=m.created_at,
            )
            for m in models
        ]

    async def delete_all_by_id(self, chat_id: int) -> None:
        subscription_ids = select(SubscriptionModel.id).where(
            SubscriptionModel.telegram_chat_id == chat_id
        )

        await self.session.execute(
            delete(NotificationLogModel).where(
                NotificationLogModel.subscription_id.in_(subscription_ids)
            )
        )

        await self.session.execute(
            delete(SubscriptionModel).where(
                SubscriptionModel.telegram_chat_id == chat_id
            )
        )

        await self.session.commit()

    async def delete_by_id(self, chat_id: int, subscription_id: int) -> bool:
        owned_subscription = await self.session.execute(
            select(SubscriptionModel.id)
            .where(
                SubscriptionModel.id == subscription_id,
                SubscriptionModel.telegram_chat_id == chat_id,
            )
            .with_for_update()
        )
        if owned_subscription.scalar_one_or_none() is None:
            return False

        try:
            await self.session.execute(
                delete(NotificationLogModel).where(
                    NotificationLogModel.subscription_id == subscription_id
                )
            )
            result = await self.session.execute(
                delete(SubscriptionModel).where(
                    SubscriptionModel.id == subscription_id,
                    SubscriptionModel.telegram_chat_id == chat_id,
                )
            )
            await self.session.commit()
            return result.rowcount > 0
        except Exception:
            await self.session.rollback()
            raise

    async def get_by_id(
        self, chat_id: int, subscription_id: int
    ) -> SearchSubscription | None:
        result = await self.session.execute(
            select(SubscriptionModel).where(
                SubscriptionModel.id == subscription_id,
                SubscriptionModel.telegram_chat_id == chat_id,
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None

        return SearchSubscription(
            id=model.id,
            telegram_chat_id=model.telegram_chat_id,
            role=model.role,
            duration_days=model.duration_days,
            is_active=model.is_active,
            created_at=model.created_at,
        )

    async def deactivate_expired(self) -> None:
        stmt = (
            update(SubscriptionModel)
            .where(
                SubscriptionModel.is_active == True,
                SubscriptionModel.expires_at < datetime.utcnow(),  # noqa: DTZ003 - DB timestamps are naive UTC
            )
            .values(is_active=False)
        )
        await self.session.execute(stmt)
        await self.session.commit()
