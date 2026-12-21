"""FastAPI security dependencies for authenticated reads and CSRF-bound writes."""

from secrets import compare_digest
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, Response, Security
from fastapi.security import APIKeyCookie

from app.core.dependencies import get_dependencies
from app.schemas.auth import Identity
from app.services.auth import Auth, Denied
from qx.api.schemas import ErrorEnvelope

COOKIE = "__Host-qx_session"
cookie_scheme = APIKeyCookie(name=COOKIE, scheme_name="QXSession", auto_error=False)
CookieValue = Annotated[str | None, Security(cookie_scheme)]
ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope} for code in (401, 403, 422, 503)
}


def auth(request: Request) -> Auth:
    return get_dependencies(request).auth


AuthService = Annotated[Auth, Depends(auth)]


def current_user(service: AuthService, cookie: CookieValue, response: Response) -> Identity:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return service.authenticate(cookie)
    except Denied:
        raise HTTPException(401) from None


Current = Annotated[Identity, Depends(current_user)]


def get_tenant_id(user: Current) -> UUID:
    return user.tenant_id


def same_site(request: Request) -> None:
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        raise HTTPException(403)


def login_guard(request: Request, x_qx_csrf: Annotated[Literal["login"], Header()]) -> None:
    # Requiring a custom header prevents cross-origin simple form submissions.
    same_site(request)


def csrf(request: Request, user: Current, x_qx_csrf: Annotated[str, Header()]) -> None:
    same_site(request)
    if not compare_digest(x_qx_csrf.encode(), user.csrf_token.encode()):
        raise HTTPException(403)
