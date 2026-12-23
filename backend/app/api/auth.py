from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..security import create_access_token, current_user, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


@router.post("/login")
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.query(models.User).filter_by(email=data.email.strip()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "邮箱或密码错误")
    return {
        "access_token": create_access_token(user.id), "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "display_name": user.display_name},
    }


@router.get("/me")
def me(user=Depends(current_user)):
    return {"id": user.id, "email": user.email, "display_name": user.display_name}