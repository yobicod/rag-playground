from dataclasses import asdict, dataclass
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

router = APIRouter()
ISSUER = "policy-library"
AUDIENCE = "policy-library-web"
COOKIE = "policy_session"
SESSION_SECONDS = 900
hasher = PasswordHasher()
dummy_hash = hasher.hash(uuid4().hex)


@dataclass(frozen=True)
class Identity:
    id: UUID
    tenant_id: UUID
    email: str
    role: str


class Login(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


def csrf(request: Request):
    if request.headers.get("origin") != request.app.state.settings.web_origin:
        raise HTTPException(403, "Invalid request origin")


def unauthorized():
    return HTTPException(401, "Authentication required")


def decode(token: str, secret: str) -> tuple[UUID, UUID]:
    try:
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
            options={"require": ["exp", "iss", "aud", "sub", "sid"]},
        )
        return UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None


def request_session(request: Request):
    token = request.cookies.get(COOKIE, "")
    return decode(token, request.app.state.settings.jwt_secret.get_secret_value())


async def identity(request: Request) -> Identity:
    user_id, session_id = request_session(request)
    async with request.app.state.sessions() as db:
        user = (await db.execute(text("""
            SELECT u.id, u.tenant_id, u.email, u.role FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.id = :sid AND u.id = :uid AND u.active AND s.expires_at > now()
        """), {"sid": session_id, "uid": user_id})).mappings().one_or_none()
    if user is None:
        raise unauthorized()
    return Identity(**user)


async def limit(request: Request, key: str, maximum: int, window: int):
    try:
        count = await request.app.state.broker.eval(
            """local n = redis.call('INCR', KEYS[1])
               if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
               return n""",
            1, key, window,
        )
    except RedisError:
        raise HTTPException(503, "Rate limiter unavailable") from None
    if count > maximum:
        raise HTTPException(429, "Too many attempts")


@router.post("/api/auth/login", dependencies=[Depends(csrf)])
async def login(body: Login, request: Request, response: Response):
    state = request.app.state
    peer = request.client.host if request.client else "unknown"
    email = body.email.strip().casefold()
    account_key = sha256(email.encode("utf-8")).hexdigest()
    await limit(request, f"login:{peer}", 60, 60)
    await limit(request, f"login-account:{peer}:{account_key}", 10, 60)
    async with state.sessions() as db:
        user = (await db.execute(text("""
            SELECT id, tenant_id, email, role, active, password_hash
            FROM users WHERE email = :email
        """), {"email": email})).mappings().one_or_none()
    try:
        await run_in_threadpool(hasher.verify, user["password_hash"] if user else dummy_hash, body.password)
    except (InvalidHashError, VerificationError):
        raise unauthorized() from None
    if not user or not user["active"]:
        raise unauthorized()
    expires = datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)
    async with state.sessions.begin() as db:
        session_id = await db.scalar(text("""
            INSERT INTO sessions (user_id, expires_at) VALUES (:uid, :expires) RETURNING id
        """), {"uid": user["id"], "expires": expires})
    token = jwt.encode(
        {"sub": str(user["id"]), "sid": str(session_id), "iss": ISSUER,
         "aud": AUDIENCE, "exp": expires},
        state.settings.jwt_secret.get_secret_value(), algorithm="HS256",
    )
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=state.settings.cookie_secure, samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return {"email": user["email"], "role": user["role"]}


@router.post("/api/auth/logout", dependencies=[Depends(csrf)])
async def logout(request: Request, response: Response):
    try:
        user_id, session_id = request_session(request)
    except HTTPException:
        pass
    else:
        async with request.app.state.sessions.begin() as db:
            await db.execute(text("DELETE FROM sessions WHERE id = :sid AND user_id = :uid"),
                             {"sid": session_id, "uid": user_id})
    response.delete_cookie(COOKIE, httponly=True, secure=request.app.state.settings.cookie_secure,
                           samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return {"status": "signed_out"}


@router.get("/api/me")
async def me(response: Response, user: Identity = Depends(identity)):
    response.headers["Cache-Control"] = "no-store"
    return asdict(user)
