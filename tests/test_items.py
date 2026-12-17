import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import app
from app.ratelimit import limiter


@pytest.fixture
async def client():
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    from app import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def override():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_session] = override
    limiter.reset()  # fresh rate-limit counters for every test
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await engine.dispose()


async def make_user(client, username):
    creds = {"username": username, "password": "password123"}
    assert (await client.post("/auth/register", json=creds)).status_code == 201
    r = await client.post("/auth/token", data=creds)
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
async def auth(client):
    return await make_user(client, "alice")


async def test_crud(client, auth):
    r = await client.post("/items", json={"name": "pen", "price": 1.5}, headers=auth)
    assert r.status_code == 201
    item_id = r.json()["id"]

    assert (await client.get(f"/items/{item_id}")).json()["name"] == "pen"
    assert len((await client.get("/items")).json()) == 1

    r = await client.patch(f"/items/{item_id}", json={"price": 2}, headers=auth)
    assert r.json()["price"] == 2

    assert (await client.delete(f"/items/{item_id}", headers=auth)).status_code == 204
    assert (await client.get(f"/items/{item_id}")).status_code == 404


async def test_validation(client, auth):
    r = await client.post("/items", json={"name": "", "price": -1}, headers=auth)
    assert r.status_code == 422


async def test_write_requires_token(client):
    assert (await client.post("/items", json={"name": "pen", "price": 1})).status_code == 401
    assert (await client.get("/items")).status_code == 200  # reading stays public
    bad = {"Authorization": "Bearer garbage"}
    assert (await client.delete("/items/1", headers=bad)).status_code == 401


async def test_auth_flow(client, auth):
    assert (await client.get("/auth/me", headers=auth)).json()["username"] == "alice"
    dup = await client.post("/auth/register", json={"username": "alice", "password": "password123"})
    assert dup.status_code == 409
    wrong = await client.post("/auth/token", data={"username": "alice", "password": "nope-nope"})
    assert wrong.status_code == 401


async def test_only_owner_can_modify(client, auth):
    r = await client.post("/items", json={"name": "pen", "price": 1}, headers=auth)
    assert r.json()["owner_id"] is not None
    item_id = r.json()["id"]

    bob = await make_user(client, "bob")
    patch = await client.patch(f"/items/{item_id}", json={"price": 9}, headers=bob)
    assert patch.status_code == 403
    assert (await client.delete(f"/items/{item_id}", headers=bob)).status_code == 403
    assert (await client.get(f"/items/{item_id}")).json()["price"] == 1  # unchanged

    assert (await client.delete("/items/999", headers=bob)).status_code == 404
    assert (await client.delete(f"/items/{item_id}", headers=auth)).status_code == 204


async def test_list_my_items(client, auth):
    bob = await make_user(client, "bob")
    await client.post("/items", json={"name": "pen", "price": 1}, headers=auth)
    await client.post("/items", json={"name": "cup", "price": 2}, headers=bob)

    mine = await client.get("/items/mine", headers=auth)
    assert [i["name"] for i in mine.json()] == ["pen"]
    assert [i["name"] for i in (await client.get("/items/mine", headers=bob)).json()] == ["cup"]
    assert len((await client.get("/items")).json()) == 2  # public list still shows all
    assert (await client.get("/items/mine")).status_code == 401


async def login(client, username="alice"):
    r = await client.post("/auth/token", data={"username": username, "password": "password123"})
    return r.json()


async def test_refresh_rotation(client, auth):
    first = await login(client)
    assert first["refresh_token"]

    r = await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert r.status_code == 200
    second = r.json()
    assert second["refresh_token"] != first["refresh_token"]
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {second['access_token']}"})
    assert me.status_code == 200

    # old token is single-use; replaying it revokes the whole chain
    replay = await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert replay.status_code == 401
    after = await client.post("/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert after.status_code == 401


async def test_refresh_invalid_and_logout(client, auth):
    bad = await client.post("/auth/refresh", json={"refresh_token": "nope"})
    assert bad.status_code == 401

    tokens = await login(client)
    out = await client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert out.status_code == 204
    r = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401


async def test_login_rate_limit(client, auth):
    creds = {"username": "alice", "password": "wrong-password"}
    codes = [(await client.post("/auth/token", data=creds)).status_code for _ in range(7)]
    # `auth` already used 1 attempt; limit is 5/minute -> the rest are blocked
    assert codes[:4] == [401] * 4
    assert 429 in codes
    assert codes[-1] == 429
    # other endpoints are not affected
    assert (await client.get("/health")).status_code == 200
