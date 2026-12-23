from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import app_settings, schemas
from ..db import get_db
from .deps import current_user

router = APIRouter(prefix="/api/v1/settings", tags=["API 设置"])


@router.get("/ai")
def get_ai_settings(db: Session = Depends(get_db), user=Depends(current_user)):
    return app_settings.public_settings(db)


@router.put("/ai")
def save_ai_settings(data: schemas.AISettingsIn, db: Session = Depends(get_db), user=Depends(current_user)):
    try:
        app_settings.save_ai_settings(db, data.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return app_settings.public_settings(db)


@router.post("/ai/test")
def test_ai_settings(data: schemas.AISettingsTestIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """用 1x1 图片做最小连通性测试；可直接测试未保存的表单值。"""
    overrides = {k: v for k, v in data.model_dump(exclude={"target"}).items() if v is not None}
    settings = app_settings.get_ai_settings(db)
    settings.update(overrides)
    ok, message = app_settings.probe_connection(settings, data.target)
    return {"ok": ok, "message": message, "target": data.target}