"""Password hashing, JWT tokens and role-based access dependencies."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User, UserRole, Vendor, VendorStatus

# tokenUrl lets the Swagger UI "Authorize" button log in for you.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_access_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


_unauthorized = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid or expired token",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorized
    # Role is re-read from the DB (not trusted from the token) so a role change applies immediately.
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized
    return user


def require_roles(*roles: UserRole):
    """Usage: `user: User = Depends(require_roles(UserRole.admin))`"""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action")
        return user

    return checker


def get_approved_vendor(
    user: User = Depends(require_roles(UserRole.vendor)), db: Session = Depends(get_db)
) -> Vendor:
    """Vendors can only sell after an admin approves them."""
    vendor = db.query(Vendor).filter(Vendor.user_id == user.id).one_or_none()
    if vendor is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vendor profile not found")
    if vendor.status != VendorStatus.approved:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Vendor account is {vendor.status.value}")
    return vendor
