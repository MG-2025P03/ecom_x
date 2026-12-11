"""Password hashing (PBKDF2, stdlib only) and stateless JWT auth shared by all services."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from common.config import Settings

ALGORITHM = "HS256"
_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), _ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def create_token(settings: Settings, user_id: int, email: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_ttl_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


class CurrentUser(BaseModel):
    id: int
    email: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"


def build_auth(settings: Settings):
    """Returns (get_current_user, require_admin, get_optional_current_user) dependencies. Each service validates the JWT itself
    (zero-trust between services; the gateway is not the only line of defence)."""
    bearer = HTTPBearer(auto_error=False)

    def get_optional_current_user(
        creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    ) -> Optional[CurrentUser]:
        if creds is None:
            return None
        try:
            claims = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=[ALGORITHM])
            return CurrentUser(id=int(claims["sub"]), email=claims["email"], role=claims["role"])
        except (jwt.PyJWTError, KeyError, ValueError):
            raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})

    def get_current_user(user: Optional[CurrentUser] = Depends(get_optional_current_user)) -> CurrentUser:
        if user is None:
            raise HTTPException(401, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"})
        return user

    def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not user.is_admin:
            raise HTTPException(403, "Admin role required")
        return user

    return get_current_user, require_admin, get_optional_current_user
