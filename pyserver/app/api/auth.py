from fastapi import APIRouter, Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from uuid import UUID
from app.database import get_db
from app.models import User, UserSession
from app.schemas.auth import (
    UserRegisterReq, UserRegisterResp, UserLoginReq, UserLoginResp,
    UserInfo, TokenRefreshReq, LLMConfigReq, LLMConfigItem
)
from app.utils.security import (
    hash_password, verify_password, create_access_token,
    create_refresh_token, decode_token
)
from app.config import settings
from datetime import datetime, timezone, timedelta

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])
security = HTTPBearer()


def get_current_user(cred: HTTPAuthorizationCredentials = Depends(security),
                      db: Session = Depends(get_db)) -> User:
    token = cred.credentials
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效token")
    try:
        uid = UUID(payload["sub"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效token")
    user = db.query(User).filter(User.id == uid).first()
    if not user or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不可用")
    return user


@router.post("/register", response_model=UserRegisterResp)
def register(req: UserRegisterReq, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(status_code=4001, detail="用户名已存在")
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=4001, detail="邮箱已存在")
    user = User(
        username=req.username,
        email=req.email,
        password_hash=hash_password(req.password),
        display_name=req.display_name or req.username,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserRegisterResp(user_id=user.id, username=user.username)


@router.post("/login", response_model=UserLoginResp)
def login(req: UserLoginReq, db: Session = Depends(get_db)):
    user = db.query(User).filter(
        (User.username == req.account) | (User.email == req.account)
    ).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=4001, detail="账号或密码错误")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    access_token = create_access_token({"sub": str(user.id)})
    refresh_token = create_refresh_token({"sub": str(user.id)})
    return UserLoginResp(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserInfo(
            user_id=user.id, username=user.username,
            email=user.email, display_name=user.display_name,
            role=user.role, last_login_at=user.last_login_at
        )
    )


@router.post("/refresh", response_model=dict)
def refresh(req: TokenRefreshReq, db: Session = Depends(get_db)):
    payload = decode_token(req.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=4001, detail="无效refresh token")
    try:
        uid = UUID(payload["sub"])
    except Exception:
        raise HTTPException(status_code=4001, detail="无效token")
    user = db.query(User).filter(User.id == uid).first()
    if not user:
        raise HTTPException(status_code=4003, detail="用户不存在")
    access_token = create_access_token({"sub": str(user.id)})
    return {"access_token": access_token, "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60}


@router.get("/me", response_model=UserInfo)
def get_me(current_user: User = Depends(get_current_user)):
    return UserInfo(
        user_id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        display_name=current_user.display_name,
        role=current_user.role,
        last_login_at=current_user.last_login_at
    )


@router.post("/llm-configs", response_model=dict)
def save_llm_config(req: LLMConfigReq, db: Session = Depends(get_db),
                     current_user: User = Depends(get_current_user)):
    from app.models import UserLLMCredential
    from app.utils.security import hash_password
    cred = UserLLMCredential(
        user_id=current_user.id,
        name=f"{req.model}@{req.provider}",
        provider=req.provider,
        base_url=req.base_url,
        api_key_encrypted=hash_password(req.api_key),
        model=req.model,
        is_default=True
    )
    db.query(UserLLMCredential).filter(
        UserLLMCredential.user_id == current_user.id,
        UserLLMCredential.is_default == True
    ).update({"is_default": False})
    db.add(cred)
    db.commit()
    return {"credential_id": cred.id, "saved": True}


@router.get("/llm-configs", response_model=list)
def list_llm_configs(db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    from app.models import UserLLMCredential
    creds = db.query(UserLLMCredential).filter(
        UserLLMCredential.user_id == current_user.id
    ).all()
    return [
        {"id": str(c.id), "name": c.name, "provider": c.provider,
         "base_url": c.base_url, "model": c.model, "is_default": c.is_default}
        for c in creds
    ]
