from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .database import get_session
from .models import RefreshTokenModel, UserModel
from .ratelimit import limiter
from .schemas import RefreshRequest, Token, UserCreate, UserRead
from .security import (
    authenticate,
    create_access_token,
    get_current_user,
    hash_password,
    hash_refresh_token,
    issue_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, session: AsyncSession = Depends(get_session)):
    exists = await session.scalar(select(UserModel).where(UserModel.username == data.username))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    user = UserModel(username=data.username, hashed_password=await hash_password(data.password))
    session.add(user)
    await session.commit()
    return user


@router.post("/token", response_model=Token)
@limiter.limit(lambda: get_settings().login_rate_limit)
async def login(
    request: Request,  # required by slowapi to identify the client
    form: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
):
    user = await authenticate(session, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    refresh = issue_refresh_token(session, user.id)
    await session.commit()
    return Token(access_token=create_access_token(user.username), refresh_token=refresh)


async def _find_refresh_token(session: AsyncSession, raw: str) -> RefreshTokenModel | None:
    return await session.scalar(
        select(RefreshTokenModel).where(RefreshTokenModel.token_hash == hash_refresh_token(raw))
    )


@router.post("/refresh", response_model=Token)
async def refresh(data: RefreshRequest, session: AsyncSession = Depends(get_session)):
    """Exchange a refresh token for a new access + refresh token (rotation)."""
    invalid = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Invalid refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    rt = await _find_refresh_token(session, data.refresh_token)
    if rt is None:
        raise invalid
    if rt.revoked:
        # An already-used token came back: assume theft, revoke the user's whole session chain.
        await session.execute(
            update(RefreshTokenModel)
            .where(RefreshTokenModel.user_id == rt.user_id)
            .values(revoked=True)
        )
        await session.commit()
        raise invalid
    expires_at = rt.expires_at if rt.expires_at.tzinfo else rt.expires_at.replace(tzinfo=UTC)
    if expires_at < datetime.now(UTC):
        raise invalid
    user = await session.get(UserModel, rt.user_id)
    if user is None:
        raise invalid

    rt.revoked = True
    new_refresh = issue_refresh_token(session, user.id)
    await session.commit()
    return Token(access_token=create_access_token(user.username), refresh_token=new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, session: AsyncSession = Depends(get_session)):
    rt = await _find_refresh_token(session, data.refresh_token)
    if rt is not None and not rt.revoked:
        rt.revoked = True
        await session.commit()


@router.get("/me", response_model=UserRead)
async def me(user: UserModel = Depends(get_current_user)):
    return user
