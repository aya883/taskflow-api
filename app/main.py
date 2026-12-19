"""TaskFlow API - a small task-management REST service with built-in observability."""

import logging
import time
import uuid
from datetime import UTC, datetime
from threading import Lock

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app.telemetry import IN_FLIGHT, LATENCY, REQUESTS, TASKS, VERSION, log, tracer

app = FastAPI(title="TaskFlow API", version=VERSION, description="Tiny task API for the DevOps project")
QUIET = {"/metrics", "/health", "/ready"}  # probes/scrapes: measured, but not logged


@app.middleware("http")
async def observe(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    start = time.perf_counter()
    with IN_FLIGHT.track_inprogress():
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"fields": {"request_id": request_id}})
            response = JSONResponse({"detail": "internal server error"}, status_code=500)
    route, elapsed = getattr(request.scope.get("route"), "path", "unmatched"), time.perf_counter() - start
    REQUESTS.labels(request.method, route, str(response.status_code)).inc()
    LATENCY.labels(request.method, route).observe(elapsed)
    response.headers["X-Request-ID"] = request_id
    response.headers.update(  # security headers (fixes OWASP ZAP findings)
        {
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Frame-Options": "DENY",
            "Cache-Control": "no-store",
        }
    )
    if route not in QUIET:
        log.log(
            logging.WARNING if response.status_code >= 400 else logging.INFO,
            "request",
            extra={
                "fields": {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "route": route,
                    "status": response.status_code,
                    "duration_ms": round(elapsed * 1000, 2),
                }
            },
        )
    return response


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    done: bool | None = None


class Task(TaskIn):
    id: str
    done: bool = False
    created_at: datetime


_db: dict[str, Task] = {}
_lock = Lock()
TASKS.labels("true").set_function(lambda: sum(t.done for t in _db.values()))
TASKS.labels("false").set_function(lambda: sum(not t.done for t in _db.values()))


def _get_or_404(task_id: str) -> Task:
    if task_id not in _db:
        raise HTTPException(status_code=404, detail="task not found")
    return _db[task_id]


@app.get("/health", tags=["ops"])
def health() -> dict:
    return {"status": "ok", "version": VERSION}


@app.get("/ready", tags=["ops"])
def ready() -> dict:
    return {"status": "ready", "tasks": len(_db)}


@app.get("/metrics", tags=["ops"], include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/tasks", response_model=list[Task], tags=["tasks"])
def list_tasks(done: bool | None = None) -> list[Task]:
    return [t for t in _db.values() if done is None or t.done == done]


@app.post("/tasks", response_model=Task, status_code=201, tags=["tasks"])
def create_task(body: TaskIn) -> Task:
    with tracer.start_as_current_span("store.insert") as span:  # custom child span, visible in Jaeger
        task = Task(id=uuid.uuid4().hex[:8], created_at=datetime.now(UTC), **body.model_dump())
        with _lock:
            _db[task.id] = task
        span.set_attribute("task.id", task.id)
    log.info("task created", extra={"fields": {"task_id": task.id}})
    return task


@app.get("/tasks/{task_id}", response_model=Task, tags=["tasks"])
def get_task(task_id: str) -> Task:
    return _get_or_404(task_id)


@app.patch("/tasks/{task_id}", response_model=Task, tags=["tasks"])
def update_task(task_id: str, body: TaskPatch) -> Task:
    with _lock:
        _db[task_id] = _get_or_404(task_id).model_copy(update=body.model_dump(exclude_none=True))
    return _db[task_id]


@app.delete("/tasks/{task_id}", status_code=204, tags=["tasks"])
def delete_task(task_id: str) -> Response:
    with _lock:
        del _db[_get_or_404(task_id).id]
    return Response(status_code=204)


FastAPIInstrumentor.instrument_app(app, excluded_urls="health,ready,metrics")
