import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .database import get_session
from .models import RefreshTokenModel, UserModel

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")
_hasher = PasswordHash.recommended()


# Hashing is CPU-heavy: run it in a thread so the event loop is not blocked.
async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, hashed: str) -> bool:
    return await asyncio.to_thread(_hasher.verify, password, hashed)


def create_access_token(username: str) -> str:
    s = get_settings()
    expire = datetime.now(UTC) + timedelta(minutes=s.access_token_expire_minutes)
    return jwt.encode({"sub": username, "exp": expire}, s.secret_key, algorithm=s.jwt_algorithm)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_refresh_token(session: AsyncSession, user_id: int) -> str:
    """Add a new refresh token to the session (caller commits) and return the raw value."""
    raw = secrets.token_urlsafe(48)
    expires = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_expire_days)
    session.add(
        RefreshTokenModel(user_id=user_id, token_hash=hash_refresh_token(raw), expires_at=expires)
    )
    return raw


async def authenticate(session: AsyncSession, username: str, password: str) -> UserModel | None:
    user = await session.scalar(select(UserModel).where(UserModel.username == username))
    if user is None or not await verify_password(password, user.hashed_password):
        return None
    return user


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> UserModel:
    s = get_settings()
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, s.secret_key, algorithms=[s.jwt_algorithm])
        username = payload.get("sub")
    except jwt.PyJWTError:
        raise unauthorized from None
    if not username:
        raise unauthorized
    user = await session.scalar(select(UserModel).where(UserModel.username == username))
    if user is None:
        raise unauthorized
    return user
