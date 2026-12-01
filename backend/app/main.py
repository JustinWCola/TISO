import asyncio
import json
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .amap_settings import read_settings, remote_origin, router as amap_settings_router, routing_key
from .core.mainland import inside_mainland
from .providers.amap import AmapProvider
from .providers.amap_config import AmapRoutingConfig
from .metro_job import metro_estimate
from .metro_store import MetroStore
from .query_store import QueryStore, ScheduleInput, ScheduleState
from .scheduler import run_scheduler
from .schemas import DRIVING_MAX_POINTS, DRIVING_MAX_REQUESTS, Destination, Parameters
from .tasks import TERMINAL, Jobs, now

PREFIX = "/api/v1"
JOBS = f"{PREFIX}/isochrones/jobs"
HISTORY = f"{PREFIX}/isochrones/history"
SCHEDULES = f"{PREFIX}/isochrones/schedules"


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(follow_redirects=False) as client:
        app.state.amap_client = client
        app.state.amap_settings = read_settings()
        key = routing_key(app.state.amap_settings)
        routing_config = AmapRoutingConfig.from_env()
        store = app.state.query_store = QueryStore()
        manager = Jobs(AmapProvider(key, client, routing_config) if key else None, store, routing_config=routing_config)
        app.state.jobs = manager
        app.state.metro_store = metro_store = MetroStore(client)
        scheduler = asyncio.create_task(run_scheduler(store, manager))
        try:
            yield
        finally:
            scheduler.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler
            if metro_store.task and not metro_store.task.done():
                metro_store.task.cancel()
                with suppress(asyncio.CancelledError):
                    await metro_store.task
            if manager.active and not manager.active.done():
                for job in manager.items.values():
                    if job.task is manager.active:
                        job.cancel()
                with suppress(asyncio.CancelledError):
                    await manager.active
            store.close()


app = FastAPI(title="TISO", lifespan=lifespan)
app.include_router(amap_settings_router)


@app.middleware("http")
async def check_remote_origin(request: Request, call_next):
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and (origin := remote_origin(request))
        and request.headers.get("origin") != origin
    ):
        return JSONResponse(status_code=403, content={"error": {
            "code": "invalid_origin", "message": "请从 TISO 页面发起请求", "details": {},
        }})
    return await call_next(request)


def fail(status_code: int, code: str, message: str, **details):
    raise HTTPException(status_code, detail={"code": code, "message": message, "details": details})


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, error: StarletteHTTPException):
    detail = error.detail
    if not isinstance(detail, dict):
        detail = {"code": "http_error", "message": str(detail), "details": {}}
    return JSONResponse(status_code=error.status_code, content={"error": detail}, headers=error.headers)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {
        "code": "invalid_parameters", "message": "请求参数无效",
        "details": [{"field": ".".join(map(str, item["loc"])), "type": item["type"]}
                    for item in error.errors()],
    }})


@app.get(f"{PREFIX}/health")
async def health():
    return {"status": "ok"}


@app.get(f"{PREFIX}/capabilities")
async def capabilities(request: Request):
    providers = ["amap"] if request.app.state.jobs.amap else []
    return {
        "providers": providers, "modes": ["driving", "metro"], "traffic_modes": ["current", "static"],
        "coordinate_system": "GCJ-02", "max_points": DRIVING_MAX_POINTS, "max_requests": DRIVING_MAX_REQUESTS,
        "sampling": "adaptive", "grid": "hexagonal",
        "supports_departure_time": False, "supports_arrival_time": False,
        "mode_capabilities": {
            "driving": {"traffic_modes": ["current"], "supports_arrival_time": False},
            "metro": {"traffic_modes": ["static"], "supports_arrival_time": False,
                      "automatic_city": True, "local_networks": True, "max_requests": 0},
        },
    }


@app.post(f"{PREFIX}/isochrones/estimate")
async def estimate_job(params: Parameters, request: Request):
    validate_destination(params.destination)
    if params.mode == "metro":
        return metro_estimate(params, request.app.state.metro_store.status(params.destination))
    jobs = request.app.state.jobs
    return jobs.estimate(jobs.with_driving_defaults(params))


def validate_destination(destination: Destination) -> None:
    if not inside_mainland(destination.lng, destination.lat):
        fail(422, "destination_outside_scope", "目的地须位于中国大陆陆地区域")


@app.get(HISTORY)
async def history(request: Request, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    rows = request.app.state.query_store.history(limit + 1, offset)
    return {"items": rows[:limit], "more": len(rows) > limit}


@app.get(f"{HISTORY}/{{job_id}}")
async def history_result(job_id: str, request: Request):
    record = request.app.state.query_store.result(job_id)
    if record is None:
        fail(404, "history_not_found", "历史结果不存在")
    return record


@app.delete(f"{HISTORY}/{{job_id}}")
async def delete_history(job_id: str, request: Request):
    if not request.app.state.query_store.delete_result(job_id):
        fail(404, "history_not_found", "历史结果不存在")
    request.app.state.jobs.items.pop(job_id, None)
    return {"deleted": True}


@app.get(SCHEDULES)
async def schedules(request: Request):
    return request.app.state.query_store.schedules()


@app.post(SCHEDULES, status_code=201)
async def create_schedule(settings: ScheduleInput, request: Request):
    if settings.params.mode != "driving":
        fail(422, "schedule_driving_only", "定时查询仅支持驾车")
    validate_destination(settings.params.destination)
    jobs = request.app.state.jobs
    if jobs.amap is None:
        fail(422, "provider_unavailable", "请先配置高德 Web 服务 Key")
    params = jobs.with_driving_defaults(settings.params)
    if not jobs.estimate(params)["fits_budget"]:
        fail(422, "budget_exceeded", "超出计算预算")
    return request.app.state.query_store.create_schedule(settings.model_copy(update={"params": params}), now())


@app.patch(f"{SCHEDULES}/{{schedule_id}}")
async def set_schedule(schedule_id: str, state: ScheduleState, request: Request):
    record = request.app.state.query_store.set_schedule(schedule_id, state.enabled, now())
    if record is None:
        fail(404, "schedule_not_found", "定时查询不存在")
    return record


@app.delete(f"{SCHEDULES}/{{schedule_id}}")
async def delete_schedule(schedule_id: str, request: Request):
    if not request.app.state.query_store.delete_schedule(schedule_id):
        fail(404, "schedule_not_found", "定时查询不存在")
    return {"deleted": True}


@app.post(f"{PREFIX}/metro/networks", status_code=202)
async def create_metro_network(destination: Destination, request: Request):
    validate_destination(destination)
    try:
        return request.app.state.metro_store.start(destination)
    except ValueError as error:
        fail(409, "metro_build_busy", str(error))


@app.post(JOBS, status_code=202)
async def create_job(params: Parameters, request: Request):
    manager: Jobs = request.app.state.jobs
    params = manager.with_driving_defaults(params)
    manager.prune()
    validate_destination(params.destination)
    network = None
    if params.mode == "metro":
        network = request.app.state.metro_store.lookup(params.destination)
        if network is None:
            fail(409, "metro_network_missing", "请先生成目的地城市的地铁路网")
        budget = metro_estimate(params, network.summary())
    else:
        if manager.amap is None:
            fail(422, "provider_unavailable", "请在高德设置中配置 Web 服务 Key")
        budget = manager.estimate(params)
    if not budget["fits_budget"]:
        fail(422, "budget_exceeded", "超出计算预算", **budget)
    if manager.active and not manager.active.done():
        fail(409, "job_busy", "已有任务正在运行")
    return manager.create(params, budget["total_points"], network).snapshot()


def get_job(request: Request, job_id: str):
    manager: Jobs = request.app.state.jobs
    manager.prune()
    job = manager.items.get(job_id)
    if job is None:
        fail(404, "job_not_found", "任务不存在或已过期")
    return job


@app.get(f"{JOBS}/{{job_id}}")
async def job_status(job_id: str, request: Request):
    return get_job(request, job_id).snapshot()


@app.post(f"{JOBS}/{{job_id}}/cancel")
async def cancel(job_id: str, request: Request):
    job = get_job(request, job_id)
    job.cancel()
    return job.snapshot()


@app.get(f"{JOBS}/{{job_id}}/result")
async def job_result(job_id: str, request: Request):
    job = get_job(request, job_id)
    if job.result is None:
        fail(409, "result_unavailable", "任务暂无结果", status=job.status)
    return job.result


@app.get(f"{JOBS}/{{job_id}}/preview")
async def job_preview(job_id: str, request: Request):
    job = get_job(request, job_id)
    if job.preview is None:
        fail(409, "preview_unavailable", "任务暂无预览", status=job.status)
    return job.preview


@app.get(f"{JOBS}/{{job_id}}/samples")
async def job_samples(job_id: str, request: Request, after: int = Query(0, ge=0)):
    samples = get_job(request, job_id).samples
    start = min(after, len(samples))
    batch = samples[start:start + 256]
    return {"samples": batch, "next": start + len(batch)}


@app.get(f"{JOBS}/{{job_id}}/events")
async def job_events(job_id: str, request: Request):
    job = get_job(request, job_id)

    async def stream():
        event = "snapshot"
        while True:
            changed = job.changed
            snapshot = job.snapshot()
            yield f'event: {event}\nid: {snapshot["sequence"]}\ndata: {json.dumps(snapshot)}\n\n'
            if snapshot["status"] in TERMINAL:
                return
            try:
                await asyncio.wait_for(changed.wait(), 10)
            except TimeoutError:
                event = "heartbeat"
            else:
                event = {
                    "completed": "completed", "partial": "completed",
                    "failed": "failed", "cancelled": "cancelled",
                }.get(job.status, "progress")

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
    })
