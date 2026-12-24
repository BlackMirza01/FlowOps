from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.auth import create_token, get_current_user, verify_password
from flowops.database import get_db
from flowops.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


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
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Bad credentials")
    return {"access_token": create_token(user), "token_type": "bearer", "user": UserOut.model_validate(user, from_attributes=True)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
