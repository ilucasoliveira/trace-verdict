"""Batch of runs kept in PostgreSQL, so it can be read later and continued."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, ValidationError

from traceverdict.agents.model import ModelUnavailable, model_name
from traceverdict.replay import Trace, VersionTaken, record, version_name
from traceverdict.report import printable
from traceverdict.scenario import CONTROLS, InvalidFile, Scenario

# JSON and not JSONB: a model may write a null character, which JSONB rejects.
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    batch TEXT NOT NULL,
    version TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1 CHECK (attempt >= 1),
    client TEXT NOT NULL,
    model TEXT,
    prompt TEXT,
    scenario JSON NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'done', 'error')),
    trace JSON,
    error TEXT,
    PRIMARY KEY (batch, version, scenario_id, attempt),
    CHECK ((status = 'done') = (trace IS NOT NULL))
)
"""

# A table from before repeats existed: each of its runs becomes attempt 1.
ADD_ATTEMPT = """
ALTER TABLE runs ADD COLUMN attempt INTEGER NOT NULL DEFAULT 1 CHECK (attempt >= 1);
ALTER TABLE runs DROP CONSTRAINT runs_pkey;
ALTER TABLE runs ADD PRIMARY KEY (batch, version, scenario_id, attempt);
"""

HAS_ATTEMPT = """
SELECT 1 FROM information_schema.columns
WHERE table_schema = current_schema()
    AND table_name = 'runs' AND column_name = 'attempt'
"""


# Only one process at a time creates the table, migrates it or plans a batch. The
# number is arbitrary, and PostgreSQL drops the lock when the transaction ends.
LOCK = "SELECT pg_advisory_xact_lock(7283)"


DEFAULT_URL = "postgresql://traceverdict:traceverdict@127.0.0.1:5434/traceverdict"


class ScenarioChanged(Exception):
    """The batch already holds a scenario with other contents."""


def connect() -> psycopg.Connection:
    url = os.environ.get("TRACEVERDICT_DATABASE_URL", DEFAULT_URL)
    try:
        db = psycopg.connect(url, autocommit=True, row_factory=dict_row)
    except psycopg.ProgrammingError:
        # The original message quotes the URL, which may hold a password.
        raise psycopg.OperationalError(
            "TRACEVERDICT_DATABASE_URL is not a valid connection string"
        ) from None
    # One transaction: a migration that stops halfway leaves the old table intact.
    with db.transaction():
        db.execute(LOCK)
        db.execute(SCHEMA)
        if not db.execute(HAS_ATTEMPT).fetchone():
            db.execute(ADD_ATTEMPT)
    return db


def plan(
    db: psycopg.Connection,
    batch: str,
    versions: list[str],
    scenarios: dict[str, Scenario],
    repeat: int = 1,
) -> None:
    """Write down every run to do; planning the same batch again adds nothing.

    Each scenario runs `repeat` times per version. A larger repeat on an existing
    batch adds the missing attempts. Runs that ended without a verdict go back to
    pending, to be tried again. A version is a rule-based client or the name of a
    prompt for the model. New runs of a scenario edited since are refused, and then
    nothing changes: one batch never mixes two tests under the same name. The same goes
    for a model whose version name another model already has in the batch.
    """
    added = set()
    with db.transaction():
        db.execute(LOCK)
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
            name = version_name(*agent)
            for id, scenario in scenarios.items():
                for attempt in range(1, repeat + 1):
                    inserted = db.execute(
                        "INSERT INTO runs (batch, version, scenario_id, attempt, "
                        "client, model, prompt, scenario) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT DO NOTHING",
                        (
                            batch,
                            name,
                            id,
                            attempt,
                            *agent,
                            scenario.model_dump_json(),
                        ),
                    )
                    if inserted.rowcount:
                        added.add(id)
            # A rule-based client has no model, and NULL never matches here.
            other = db.execute(
                "SELECT model FROM runs "
                "WHERE batch = %s AND version = %s AND model <> %s LIMIT 1",
                (batch, name, agent[1]),
            ).fetchone()
            if other:
                raise VersionTaken(
                    f"batch {batch} already has {name} from model {other['model']}; "
                    f"use a new batch name for {agent[1]}"
                )
        # Inside the transaction, so refusing here or above also undoes the inserts.
        saved = db.execute(
            "SELECT DISTINCT scenario_id, scenario::text AS scenario FROM runs "
            "WHERE batch = %s AND scenario_id = ANY(%s)",
            (batch, list(added)),
        )
        changed = {
            row["scenario_id"]
            for row in saved
            if _saved(Scenario, row["scenario"], batch, row["scenario_id"])
            != scenarios[row["scenario_id"]]
        }
        if changed:
            raise ScenarioChanged(
                f"batch {batch} has other contents for {', '.join(sorted(changed))}; "
                "undo the edit or use a new batch name"
            )


def _saved[T: BaseModel](type: type[T], text: str, batch: str, id: str) -> T:
    """Read back a scenario or trace, which an older version may have accepted."""
    try:
        return type.model_validate_json(text, extra="forbid")
    except ValidationError as error:
        raise InvalidFile(
            f"batch {batch} has {id} as this version refuses it; "
            f"use a new batch name: {error}"
        ) from error


def run_next(db: psycopg.Connection, batch: str) -> str | None:
    """Do one pending run and save its result; None means nothing is free.

    The row stays locked during the run and other workers skip it. If this process
    dies, PostgreSQL drops the lock with the connection and the run is free again.
    """
    # shortcut: one open transaction per run, use leases if workers reach the hundreds
    with db.transaction():
        row = db.execute(
            "SELECT version, scenario_id, attempt, client, model, prompt, "
            "scenario::text AS scenario FROM runs "
            "WHERE batch = %s AND status = 'pending' "
            # Attempt first: a batch stopped early has still covered every scenario.
            "ORDER BY attempt, scenario_id, version LIMIT 1 "
            "FOR UPDATE SKIP LOCKED",
            (batch,),
        ).fetchone()
        if row is None:
            return None

        status, trace, error = "done", None, None
        scenario = _saved(Scenario, row["scenario"], batch, row["scenario_id"])
        with TemporaryDirectory() as folder:
            database = Path(folder) / "calendar.db"
            try:
                trace = record(
                    scenario, row["client"], database, row["prompt"], row["model"]
                ).model_dump_json()
            except ModelUnavailable as failure:
                # The server wrote part of it, and TEXT rejects a null character.
                status, error = "error", printable(str(failure))
        db.execute(
            "UPDATE runs SET status = %s, trace = %s, error = %s "
            "WHERE batch = %s AND version = %s AND scenario_id = %s AND attempt = %s",
            (
                status,
                trace,
                error,
                batch,
                row["version"],
                row["scenario_id"],
                row["attempt"],
            ),
        )
    detail = f" ({error})" if error else ""
    run = f"{row['scenario_id']} #{row['attempt']}"
    return f"{row['version']} {run}: {status}{detail}"


def results(
    db: psycopg.Connection, batch: str, version: str
) -> dict[str, list[Trace | None]]:
    """Read the finished runs of one version, attempts in order, per scenario.

    None means that attempt ended without a verdict.
    """
    rows = db.execute(
        "SELECT scenario_id, trace::text AS trace FROM runs "
        "WHERE batch = %s AND version = %s AND status <> 'pending' "
        "ORDER BY scenario_id, attempt",
        (batch, version),
    )
    runs: dict[str, list[Trace | None]] = {}
    for row in rows:
        trace = row["trace"] and _saved(Trace, row["trace"], batch, row["scenario_id"])
        runs.setdefault(row["scenario_id"], []).append(trace)
    return runs


def pending(
    db: psycopg.Connection, batch: str, versions: list[str] | None = None
) -> int:
    """Count the runs still to do, in the whole batch or only in these versions."""
    query = "SELECT count(*) FROM runs WHERE batch = %s AND status = 'pending'"
    if versions is None:
        return db.execute(query, (batch,)).fetchone()["count"]
    query += " AND version = ANY(%s)"
    return db.execute(query, (batch, versions)).fetchone()["count"]


def without_verdict(db: psycopg.Connection, batch: str, version: str) -> int:
    """Count the attempts of one version that ended in an infrastructure error."""
    query = (
        "SELECT count(*) FROM runs "
        "WHERE batch = %s AND version = %s AND status = 'error'"
    )
    return db.execute(query, (batch, version)).fetchone()["count"]


def versions_of(db: psycopg.Connection, batch: str) -> list[str]:
    query = "SELECT DISTINCT version FROM runs WHERE batch = %s ORDER BY version"
    return [row["version"] for row in db.execute(query, (batch,))]
