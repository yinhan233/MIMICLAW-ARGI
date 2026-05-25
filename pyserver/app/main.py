from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
import os
from app.config import settings
from app.database import engine, Base
from app.api import auth, devices, telemetry, commands, agent, logs, batch, demo

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(devices.router_device)
app.include_router(telemetry.router)
app.include_router(commands.router)
app.include_router(agent.router)
app.include_router(logs.router)
app.include_router(batch.router)
app.include_router(demo.router)

static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/ui", StaticFiles(directory=static_dir, html=True), name="ui")


@app.get("/")
def root():
    if os.path.isdir(static_dir):
        return RedirectResponse(url="/ui/")
    return {"service": settings.APP_NAME}


@app.get("/health")
def health():
    return {
        "service": settings.APP_NAME,
        "version": settings.VERSION,
        "status": "running",
        "db_ready": getattr(app.state, "db_ready", False),
        "db_error": getattr(app.state, "db_error", None),
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"code": 5000, "message": f"内部错误: {str(exc)}", "data": None}
    )


@app.on_event("startup")
def startup():
    try:
        Base.metadata.create_all(bind=engine)
        app.state.db_ready = True
        app.state.db_error = None
    except Exception as e:
        app.state.db_ready = False
        app.state.db_error = str(e)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
