from fastapi import APIRouter, Depends, HTTPException, Response

from app.core.security import COOKIE, ERRORS, AuthService, CookieValue, Current, csrf, login_guard
from app.schemas.auth import Identity, Login
from app.services.auth import LIFETIME, Busy, Denied

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"], responses=ERRORS)


@router.post("/login", dependencies=[Depends(login_guard)])
def login(body: Login, service: AuthService, response: Response) -> Identity:
    try:
        user, cookie = service.login(body)
    except Denied:
        raise HTTPException(401) from None
    except Busy:
        raise HTTPException(503) from None
    response.set_cookie(
        COOKIE,
        cookie,
        max_age=int(LIFETIME.total_seconds()),
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "private, no-store"
    return user


@router.get("/me")
def me(user: Current) -> Identity:
    return user


@router.post("/logout", status_code=204, dependencies=[Depends(csrf)])
def logout(user: Current, service: AuthService, cookie: CookieValue, response: Response) -> None:
    if not cookie:
        raise HTTPException(401)
    service.logout(user, cookie)
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
