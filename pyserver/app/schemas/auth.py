from pydantic import BaseModel, EmailStr, Field
from uuid import UUID
from datetime import datetime
from typing import Optional


class UserRegisterReq(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    display_name: Optional[str] = None


class UserLoginReq(BaseModel):
    account: str
    password: str


class TokenRefreshReq(BaseModel):
    refresh_token: str


class UserInfo(BaseModel):
    user_id: UUID
    username: str
    email: str
    display_name: Optional[str] = None
    role: str = "user"
    last_login_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserRegisterResp(BaseModel):
    user_id: UUID
    username: str


class UserLoginResp(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    user: UserInfo


class LLMConfigReq(BaseModel):
    provider: str = "openai_compatible"
    base_url: str = "https://api.deepseek.com/chat/completions"
    api_key: str
    model: str = "deepseek-v4-flash"


class LLMConfigItem(BaseModel):
    id: UUID
    name: str
    provider: str
    base_url: str
    model: str
    is_default: bool

    class Config:
        from_attributes = True
