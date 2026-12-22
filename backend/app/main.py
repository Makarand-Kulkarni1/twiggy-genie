from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import Base, SessionLocal, engine
from .errors import CommerceError, commerce_error_handler
from .routers import auth, commerce, orders
from .seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)  # fine for this scale; a migration tool is a stated trade-off
    with SessionLocal() as db:
        seed_if_empty(db)
    yield


app = FastAPI(title="Twiggy Commerce API", version="0.4.0", lifespan=lifespan)

# Wide open for now; we lock this to the Vercel origin when we deploy.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

app.add_exception_handler(CommerceError, commerce_error_handler)
app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(orders.router)


@app.get("/health")
def health():
    return {"status": "ok"}