from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import EmailStr, TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool

from src.app.core.security import create_access_token, hash_password, verify_password
from src.app.db.mongo import get_users_repo
from src.app.db.repositories import EmailAlreadyRegistered, UsersRepository
from src.app.models.users import TokenResponse, UserCreate, UserOut

router = APIRouter()
email_adapter = TypeAdapter(EmailStr)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(user: UserCreate, users: UsersRepository = Depends(get_users_repo)):
    try:
        password_hash = await run_in_threadpool(hash_password, user.password)
        created = await users.create(user.email, password_hash)
    except EmailAlreadyRegistered as exc:
        raise HTTPException(status_code=409, detail="Email already registered") from exc
    return {"id": created["id"], "email": created["email"]}


@router.post("/jwt/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    users: UsersRepository = Depends(get_users_repo),
):
    try:
        email = email_adapter.validate_python(form_data.username)
    except ValidationError:
        email = None
    user = await users.get_by_email(email) if email else None
    if not user or not await run_in_threadpool(
        verify_password, form_data.password, user["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(sub=user["id"]))
