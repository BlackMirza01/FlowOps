from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.auth import create_token, get_current_user, verify_password
from flowops.config import get_settings
from flowops.database import get_db
from flowops.models import User
from flowops.ratelimit import AttemptLimiter

router = APIRouter(prefix="/auth", tags=["auth"])

_settings = get_settings()
_login_limiter = AttemptLimiter(_settings.login_max_failures, _settings.login_window_seconds)


class LoginIn(BaseModel):
    # Plain str so demo addresses like ops@bottega.local are accepted.
    email: str = Field(min_length=3)
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    throttle_key = f"{client_ip}:{email}"
    _login_limiter.check(throttle_key)

    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(body.password, user.password_hash):
        _login_limiter.record(throttle_key)
        raise HTTPException(status_code=401, detail="Bad credentials")

    _login_limiter.reset(throttle_key)
    return {
        "access_token": create_token(user),
        "token_type": "bearer",
        "user": UserOut.model_validate(user, from_attributes=True),
    }


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
