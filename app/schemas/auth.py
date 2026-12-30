from pydantic import BaseModel, EmailStr, Field

PASSWORD = Field(min_length=10, max_length=128)


class RegisterRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=150)
    tenant_slug: str = Field(
        min_length=3,
        max_length=100,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )
    owner_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = PASSWORD


class LoginRequest(BaseModel):
    tenant_slug: str = Field(max_length=100)
    email: EmailStr
    password: str = Field(max_length=128)
    code: str | None = Field(default=None, max_length=10)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = PASSWORD


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
