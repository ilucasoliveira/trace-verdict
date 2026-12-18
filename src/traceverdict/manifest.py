"""Batch of runs kept in PostgreSQL, so it can be read later and continued."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from psycopg.rows import dict_row

from traceverdict.agents.model import ModelUnavailable, model_name
from traceverdict.replay import Trace, record, version_name
from traceverdict.scenario import CONTROLS, Scenario

# JSON and not JSONB: a model may write a null character, which JSONB rejects.
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    batch TEXT NOT NULL,
    version TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    client TEXT NOT NULL,
    model TEXT,
    prompt TEXT,
    scenario JSON NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'done', 'error')),
    trace JSON,
    error TEXT,
    PRIMARY KEY (batch, version, scenario_id),
    CHECK ((status = 'done') = (trace IS NOT NULL))
)
"""


DEFAULT_URL = "postgresql://traceverdict:traceverdict@127.0.0.1:5434/traceverdict"


def connect() -> psycopg.Connection:
    url = os.environ.get("TRACEVERDICT_DATABASE_URL", DEFAULT_URL)
    db = psycopg.connect(url, autocommit=True, row_factory=dict_row)
    db.execute(SCHEMA)
    return db


def plan(
    db: psycopg.Connection,
    batch: str,
    versions: list[str],
    scenarios: dict[str, Scenario],
) -> None:
    """Write down every run to do; planning the same batch again adds nothing.

    Runs that ended without a verdict go back to pending, to be tried again.
    A version is a rule-based client or the name of a prompt for the model.
    """
    with db.transaction():
        db.execute(
            "UPDATE runs SET status = 'pending', error = NULL "
            "WHERE batch = %s AND status = 'error'",
            (batch,),
        )
        for version in versions:
            if version in CONTROLS:
                agent = (version, None, None)
            else:
                agent = ("model", model_name(), version)
            for id, scenario in scenarios.items():
                db.execute(
                    "INSERT INTO runs (batch, version, scenario_id, client, model, "
                    "prompt, scenario) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT DO NOTHING",
                    (
                        batch,
                        version_name(*agent),
                        id,
                        *agent,
                        scenario.model_dump_json(),
                    ),
                )


def run_next(db: psycopg.Connection, batch: str) -> str | None:
    """Do one pending run and save its result; None means nothing is free.

    The row stays locked during the run and other workers skip it. If this process
    dies, PostgreSQL drops the lock with the connection and the run is free again.
    """
    # shortcut: one open transaction per run, use leases if workers reach the hundreds
    with db.transaction():
        row = db.execute(
            "SELECT version, scenario_id, client, model, prompt, "
            "scenario::text AS scenario FROM runs "
            "WHERE batch = %s AND status = 'pending' "
            "ORDER BY scenario_id, version LIMIT 1 "
            "FOR UPDATE SKIP LOCKED",
            (batch,),
        ).fetchone()
        if row is None:
            return None

        status, trace, error = "done", None, None
        scenario = Scenario.model_validate_json(row["scenario"])
        with TemporaryDirectory() as folder:
            database = Path(folder) / "calendar.db"
            try:
                trace = record(
                    scenario, row["client"], database, row["prompt"], row["model"]
                ).model_dump_json()
            except ModelUnavailable as failure:
                status, error = "error", str(failure)
        db.execute(
            "UPDATE runs SET status = %s, trace = %s, error = %s "
            "WHERE batch = %s AND version = %s AND scenario_id = %s",
            (status, trace, error, batch, row["version"], row["scenario_id"]),
        )
    detail = f" ({error})" if error else ""
    return f"{row['version']} {row['scenario_id']}: {status}{detail}"


def results(
    db: psycopg.Connection, batch: str, version: str
) -> dict[str, Trace | None]:
    """Read the finished runs of one version; None means there was no verdict."""
    rows = db.execute(
        "SELECT scenario_id, trace::text AS trace FROM runs "
        "WHERE batch = %s AND version = %s AND status <> 'pending' "
        "ORDER BY scenario_id",
        (batch, version),
    )
    return {
        row["scenario_id"]: row["trace"]
        and Trace.model_validate_json(row["trace"], extra="forbid")
        for row in rows
    }


def pending(db: psycopg.Connection, batch: str) -> int:
    query = "SELECT count(*) FROM runs WHERE batch = %s AND status = 'pending'"
    return db.execute(query, (batch,)).fetchone()["count"]


def versions_of(db: psycopg.Connection, batch: str) -> list[str]:
    query = "SELECT DISTINCT version FROM runs WHERE batch = %s ORDER BY version"
    return [row["version"] for row in db.execute(query, (batch,))]
