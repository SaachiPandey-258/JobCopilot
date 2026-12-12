"""Pydantic schemas for authentication endpoints."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    """Email and password registration payload."""

    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    """Email and password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    """Public user profile returned by /me and auth endpoints."""

    id: str
    email: EmailStr
    name: str
    has_password: bool
    has_google: bool
    onboarding_completed: bool = False
    created_at: datetime


class AuthResponse(BaseModel):
    """Authentication response including user profile and CSRF token."""

    user: UserResponse
    csrf_token: str
