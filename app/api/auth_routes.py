from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.users import (
    UserRegisterRequest,
    UserLoginRequest,
    UserResponse,
    AuthResponse,
)

from app.services.user_repository import (
    create_user,
    get_user_by_email,
)

from app.services.auth_services import (
    hash_password,
    verify_password,
    create_access_token,
)

from app.core.security import get_current_user


router = APIRouter(prefix="/auth", tags=["Authentication"])


def format_user(user: dict) -> UserResponse:
    return UserResponse(
        id=str(user["_id"]),
        name=user["name"],
        email=user["email"],
        created_at=user["created_at"],
    )


# --------------------------------------------------
# REGISTER
# --------------------------------------------------

@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(request: UserRegisterRequest):

    email = str(request.email).lower().strip()

    existing_user = get_user_by_email(email)

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    hashed_password = hash_password(request.password)

    user = create_user(
        name=request.name,
        email=email,
        hashed_password=hashed_password,
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    token, expires_in = create_access_token(str(user["_id"]))

    return AuthResponse(
        access_token=token,
        expires_in=expires_in,
        user=format_user(user),
    )


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@router.post(
    "/login",
    response_model=AuthResponse,
)
def login_user(request: UserLoginRequest):

    email = str(request.email).lower().strip()

    user = get_user_by_email(email)

    if not user or not verify_password(
        request.password,
        user["password_hash"]
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    token, expires_in = create_access_token(str(user["_id"]))

    return AuthResponse(
        access_token=token,
        expires_in=expires_in,
        user=format_user(user),
    )


# --------------------------------------------------
# CURRENT USER
# --------------------------------------------------

@router.get(
    "/me",
    response_model=UserResponse,
)
def get_my_account(
    current_user: Annotated[dict, Depends(get_current_user)]
):

    return format_user(current_user)