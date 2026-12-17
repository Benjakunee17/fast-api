from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ItemModel
from .schemas import ItemCreate, ItemUpdate


class ItemRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self, skip: int = 0, limit: int = 100) -> list[ItemModel]:
        result = await self.session.scalars(
            select(ItemModel).order_by(ItemModel.id).offset(skip).limit(limit)
        )
        return list(result)

    async def list_by_owner(
        self, owner_id: int, skip: int = 0, limit: int = 100
    ) -> list[ItemModel]:
        result = await self.session.scalars(
            select(ItemModel)
            .where(ItemModel.owner_id == owner_id)
            .order_by(ItemModel.id)
            .offset(skip)
            .limit(limit)
        )
        return list(result)

    async def get(self, item_id: int) -> ItemModel | None:
        return await self.session.get(ItemModel, item_id)

    async def create(self, data: ItemCreate, owner_id: int) -> ItemModel:
        item = ItemModel(**data.model_dump(), owner_id=owner_id)
        self.session.add(item)
        await self.session.commit()
        return item

    async def update(self, item: ItemModel, data: ItemUpdate) -> ItemModel:
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(item, key, value)
        await self.session.commit()
        return item

    async def delete(self, item: ItemModel) -> None:
        await self.session.delete(item)
        await self.session.commit()
