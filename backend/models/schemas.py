from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Literal
import re


class TrainingPlan(BaseModel):
    candidate_models: List[
        Literal[
            "hist_gb_monotonic",
            "hist_gb_poisson",
            "ridge_elasticity",
            "random_forest",
            "extra_trees",
        ]
    ] = Field(min_length=1)
    use_log_price: bool = True
    enable_lags: bool = True
    outlier_clip_quantile: Optional[float] = Field(default=0.99, ge=0.9, le=1.0)
    strategy_explanation: str = ""


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatMessage] = []


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address")
        return email


def normalize_phone_number(value: Optional[str]) -> Optional[str]:
    """Normalize Indian 10-digit and international phone numbers cleanly."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    # Strip formatting spaces, hyphens, dots, parentheses
    cleaned = re.sub(r"[\s\-().]+", "", raw)
    has_plus = cleaned.startswith("+")
    digits = cleaned[1:] if has_plus else cleaned
    if not digits.isdigit():
        raise ValueError("Enter a valid mobile number (digits only, e.g. 98765 43210)")

    # Handle leading 0 on Indian 10-digit mobile numbers (e.g. 09876543210)
    if not has_plus and len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        digits = digits[1:]

    # Standard 10-digit Indian mobile number
    if not has_plus and len(digits) == 10 and digits[0] in "6789":
        return f"+91 {digits}"

    # 12-digit 91XXXXXXXXXX Indian mobile number
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return f"+91 {digits[2:]}"

    if 7 <= len(digits) <= 15:
        return f"+{digits}" if has_plus else digits

    raise ValueError("Enter a valid 10-digit mobile number (e.g. 98765 43210)")


class RegisterRequest(LoginRequest):
    name: str = Field(min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=24)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: Optional[str]) -> Optional[str]:
        return normalize_phone_number(value)


class ProfileUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=24)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must contain at least 2 characters")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: Optional[str]) -> Optional[str]:
        return normalize_phone_number(value)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class AdminCreateUserRequest(RegisterRequest):
    is_admin: bool = False
    role: Literal["admin", "owner", "employee"] = "owner"
    workspace_owner_id: Optional[int] = None


class TeamCreateEmployeeRequest(RegisterRequest):
    pass


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address")
        return email


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=2048)
    new_password: str = Field(min_length=8, max_length=128)


class StaffPasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class AdminProvisionWorkspaceRequest(RegisterRequest):
    role: Literal["owner", "admin"] = "owner"
    seed_demo: bool = False


class AdminUpdateUserRequest(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[Literal["owner", "admin"]] = None


class AdminSettingsUpdateRequest(BaseModel):
    registration_enabled: bool


class AdminTestEmailRequest(BaseModel):
    to_email: str = Field(min_length=3, max_length=254)

    @field_validator("to_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address")
        return email


