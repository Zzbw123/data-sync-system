"""FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, auth, compare, datasets, experiments, members, report
from app.core.config import AUTH_REQUIRED, CHARTS_ENABLED, ENVIRONMENT
from app.core.database import initialize_database
from app.services.auth_service import initialize_admin_from_env


app = FastAPI(
    title="数据一致性与实验证据链系统",
    description="数学建模竞赛第一版最小闭环 API：数据登记、实验导入、对比和证据链导出。",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://100.121.5.9:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(datasets.router)
app.include_router(experiments.router)
app.include_router(compare.router)
app.include_router(report.router)
app.include_router(admin.router)
app.include_router(auth.router)
app.include_router(members.router)
if CHARTS_ENABLED:
    from app.api import charts

    app.include_router(charts.router)


@app.on_event("startup")
def startup() -> None:
    initialize_database()
    init_result = initialize_admin_from_env()
    if init_result.get("created"):
        print(f"[auth] {init_result['message']}")
    if ENVIRONMENT == "production" and not AUTH_REQUIRED:
        print("[auth][warning] ENV=production but AUTH_REQUIRED=false. Protected endpoints are not enforced yet.")


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"message": str(exc)})


@app.exception_handler(FileNotFoundError)
async def file_not_found_handler(_: Request, exc: FileNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"message": str(exc)})


@app.exception_handler(IsADirectoryError)
async def is_directory_handler(_: Request, exc: IsADirectoryError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"message": str(exc)})


@app.exception_handler(NotADirectoryError)
async def not_directory_handler(_: Request, exc: NotADirectoryError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"message": str(exc)})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "message": "后端已启动，SQLite 可用。"}
