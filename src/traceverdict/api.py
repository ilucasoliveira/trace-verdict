"""HTTP API: run a scenario and read the saved result later."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from traceverdict.agents.model import ModelUnavailable
from traceverdict.replay import Trace, load_trace, record
from traceverdict.scenario import CASES, Client, load
from traceverdict.telemetry import configure

RUNS = Path("runs")

configure()
app = FastAPI(title="TraceVerdict")


class RunRequest(BaseModel, extra="forbid"):
    scenario_id: str
    client: Client


class Run(BaseModel):
    id: UUID
    trace: Trace


@app.post("/runs", status_code=201)
def create_run(request: RunRequest) -> Run:
    """Run one client on one scenario and answer when the verdict is ready."""
    # Choosing among existing files keeps the id from ever becoming a path.
    cases = {path.stem: path for path in CASES.glob("*.json")}
    if request.scenario_id not in cases:
        raise HTTPException(404, "unknown scenario")

    scenario = load(cases[request.scenario_id])
    with TemporaryDirectory() as folder:
        try:
            trace = record(scenario, request.client, Path(folder) / "calendar.db")
        except ModelUnavailable as error:
            raise HTTPException(503, f"model server failed: {error}") from error
    run = Run(id=uuid4(), trace=trace)
    RUNS.mkdir(exist_ok=True)
    _run_path(run.id).write_text(trace.model_dump_json(indent=2), encoding="utf-8")
    return run


@app.get("/runs/{id}")
def get_run(id: UUID) -> Run:
    path = _run_path(id)
    if not path.is_file():
        raise HTTPException(404, "unknown run")
    return Run(id=id, trace=load_trace(path))


def _run_path(id: UUID) -> Path:
    return RUNS / f"{id}.json"
