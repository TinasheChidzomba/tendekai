"""Who is asking? Each request is tied to one business: the logged-in owner's business,
or the public demo shop when nobody is logged in. This middleware points the database
at that business's own file for the whole request."""
from contextvars import ContextVar
from http.cookies import SimpleCookie

from . import accounts, db

COOKIE = "tk_session"
_ctx: ContextVar = ContextVar("tendekai_tenant", default=None)


def current() -> dict:
    return _ctx.get() or {"demo": True, "user": None, "business": accounts.DEMO}


def business() -> dict:
    return current()["business"]


def settings() -> dict:
    return business().get("settings") or {}


def is_demo() -> bool:
    return bool(current().get("demo"))


def token_prefix() -> str:
    b = business()
    return "" if b.get("demo") else f"b{b['id']}-"


def path_for_token(token: str):
    """Lender links carry the business number, so the right book is opened."""
    if token.startswith("b") and "-" in token:
        num = token[1:token.index("-")]
        if num.isdigit():
            return accounts.tenant_path(int(num))
    return accounts.tenant_path(0)


class TenantMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        token = None
        for k, v in scope.get("headers", []):
            if k == b"cookie":
                c = SimpleCookie()
                try:
                    c.load(v.decode("latin-1"))
                except Exception:
                    continue
                if COOKIE in c:
                    token = c[COOKIE].value
        info = accounts.from_token(token) if token else None
        if info:
            ctx = {"demo": False, "user": info["user"], "business": info["business"], "token": token}
            path = accounts.tenant_path(info["business"]["id"])
        else:
            ctx = {"demo": True, "user": None, "business": accounts.DEMO, "token": None}
            path = accounts.tenant_path(0)
        t1, t2 = db.use(path), _ctx.set(ctx)
        try:
            await self.app(scope, receive, send)
        finally:
            _ctx.reset(t2)
            db.reset_use(t1)
