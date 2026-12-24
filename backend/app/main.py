from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import check_production_settings, settings
from .db import Base, SessionLocal, engine
from .errors import CommerceError, commerce_error_handler
from .mcp_server import mcp, mcp_asgi
from .routers import auth, chat, commerce, orders
from .seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_production_settings()
    Base.metadata.create_all(engine)  # fine for this scale; a migration tool is a stated trade-off
    with SessionLocal() as db:
        seed_if_empty(db)
    async with mcp.session_manager.run():  # the MCP endpoint needs its task group running
        yield


app = FastAPI(title="Twiggy Commerce API + MCP", version="0.6.0", lifespan=lifespan)

# "*" locally; in production CORS_ORIGINS is the exact web origin (e.g. https://twiggy-genie.vercel.app).
_origins = [o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"],
    expose_headers=["mcp-session-id", "WWW-Authenticate"],
)

app.add_exception_handler(CommerceError, commerce_error_handler)
app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(orders.router)
app.include_router(chat.router)


@app.get("/", include_in_schema=False)
def home():
    """Landing JSON so opening the bare API URL explains itself instead of showing a 404."""
    return {
        "name": "Twiggy Genie API",
        "docs": "/docs",
        "health": "/health",
        "mcp": "/mcp (Streamable HTTP, header: Authorization: Bearer <token>)",
        "get_a_test_token": "POST /api/eval/token with {\"diet\",\"allergens\",\"city\",\"budget\"}",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


# MCP over Streamable HTTP at POST /mcp. Mounted last so the REST routes above always win.
app.mount("/", mcp_asgi)