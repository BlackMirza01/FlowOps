from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from flowops import database
from flowops.api import auth_routes, mocks, ops, workflows
from flowops.config import get_settings
from flowops.seed import seed_all


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_settings()
    database.init_db()
    if get_settings().seed_demo_data:
        db = database.SessionLocal()
        try:
            seed_all(db)
        finally:
            db.close()
    yield


app = FastAPI(title="FlowOps", version="0.1.0", lifespan=lifespan)

settings = get_settings()
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
if not origins:
    raise RuntimeError("FLOWOPS_CORS_ORIGINS must list at least one origin")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_routes.router)
app.include_router(mocks.router)
app.include_router(ops.router)
app.include_router(workflows.router)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "flowops"}
