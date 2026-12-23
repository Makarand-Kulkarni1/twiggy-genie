from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import Base, SessionLocal, engine
from .errors import CommerceError, commerce_error_handler
from .mcp_server import mcp, mcp_asgi
from .routers import auth, chat, commerce, orders
from .seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)  # fine for this scale; a migration tool is a stated trade-off
    with SessionLocal() as db:
        seed_if_empty(db)
    async with mcp.session_manager.run():  # the MCP endpoint needs its task group running
        yield


app = FastAPI(title="Twiggy Commerce API + MCP", version="0.6.0", lifespan=lifespan)

# Wide open for now; we lock this to the Vercel origin when we deploy.
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
    expose_headers=["mcp-session-id", "WWW-Authenticate"],
)

app.add_exception_handler(CommerceError, commerce_error_handler)
app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(orders.router)
app.include_router(chat.router)


@app.get("/health")
def health():
    return {"status": "ok"}


# MCP over Streamable HTTP at POST /mcp. Mounted last so the REST routes above always win.
app.mount("/", mcp_asgi)