from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


def _validate_bcrypt_password_length(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be no longer than 72 UTF-8 bytes")
    return password


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name must contain at least 2 non-space characters")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        return _validate_bcrypt_password_length(value)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        return _validate_bcrypt_password_length(value)


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    preferred_session_minutes: Literal[25, 30, 45]
    default_daily_hours: float
    explanation_style: Literal["standard", "simplified"]

    model_config = {"from_attributes": True}


class UserPreferencesUpdate(BaseModel):
    preferred_session_minutes: Literal[25, 30, 45] | None = None
    default_daily_hours: float | None = Field(default=None, ge=0.5, le=12)
    explanation_style: Literal["standard", "simplified"] | None = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
