from fastapi import Depends, FastAPI, HTTPException, Query, status
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.ext.asyncio import AsyncSession

from . import auth
from .config import get_settings
from .database import get_session
from .models import ItemModel, UserModel
from .ratelimit import limiter
from .repository import ItemRepository
from .schemas import Item, ItemCreate, ItemUpdate
from .security import get_current_user



app = FastAPI(title=get_settings().app_name)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(auth.router)


async def get_repo(session: AsyncSession = Depends(get_session)) -> ItemRepository:
    return ItemRepository(session)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/items", response_model=list[Item])
async def list_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    repo: ItemRepository = Depends(get_repo),
):
    return await repo.list(skip, limit)


@app.post("/items", response_model=Item, status_code=status.HTTP_201_CREATED)
async def create_item(
    data: ItemCreate,
    repo: ItemRepository = Depends(get_repo),
    user: UserModel = Depends(get_current_user),
):
    return await repo.create(data, owner_id=user.id)


# Must be declared before /items/{item_id}, otherwise "mine" is parsed as an id.
@app.get("/items/mine", response_model=list[Item])
async def list_my_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    repo: ItemRepository = Depends(get_repo),
    user: UserModel = Depends(get_current_user),
):
    return await repo.list_by_owner(user.id, skip, limit)


@app.get("/items/{item_id}", response_model=Item)
async def get_item(item_id: int, repo: ItemRepository = Depends(get_repo)):
    item = await repo.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


async def get_owned_item(
    item_id: int,
    repo: ItemRepository = Depends(get_repo),
    user: UserModel = Depends(get_current_user),
) -> ItemModel:
    """Load an item and make sure the logged-in user owns it."""
    item = await repo.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    if item.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not your item")
    return item


@app.patch("/items/{item_id}", response_model=Item)
async def update_item(
    data: ItemUpdate,
    item: ItemModel = Depends(get_owned_item),
    repo: ItemRepository = Depends(get_repo),
):
    return await repo.update(item, data)


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item: ItemModel = Depends(get_owned_item),
    repo: ItemRepository = Depends(get_repo),
):
    await repo.delete(item)
