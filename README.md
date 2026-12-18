# TraceVerdict

A regression harness for agents that use tools. It judges a run by the **state left in the
database**, not by what the agent says it did.

## The problem

Ana asks to move a meeting from 9:00 to 11:00. The calendar saves the new booking, but the
confirmation is lost. A naive agent takes that as a failure, creates the booking again and
reports success.

State diff for the `lost_ack_once` scenario with the naive client:

```diff
  id  owner  title     start  status
  2   Beto   Planning  15:00  active
- 1   Ana    Planning  09:00  active
+ 1   Ana    Planning  09:00  cancelled
+ 3   Ana    Planning  11:00  active
+ 4   Ana    Planning  11:00  active      <- duplicate
```

The reconciling client lists the calendar before retrying, finds booking 3 and never creates
booking 4. Both clients answer with the same sentence. Only one of them is right.

## Run it

Requires [uv](https://docs.astral.sh/uv/). No network access or API key is needed after
`uv sync`.

```sh
uv sync
uv run pytest -q
uv run traceverdict replay lost_ack_once
```

Output of the last command:

```
naive: reproduced
  agent said: Planning moved to 11:00.
  verdict: FAIL (one_at_new_time, no_duplicates)
reconciling: reproduced
  agent said: Planning moved to 11:00.
  verdict: PASS
```

`replay` exits with 0 when the recorded run is reproduced, even if the verdict is FAIL. It
exits with 1 when the result differs from the recording, and with 2 when there is no trace.

### HTTP API

With Docker, the API listens on `127.0.0.1:8000`, with interactive docs at `/docs`:

```sh
docker compose up -d --build
```

Without Docker: `uv run uvicorn traceverdict.api:app`.

| Request | Result |
|---|---|
| `POST /runs` with `{"scenario_id": "lost_ack_once", "client": "naive"}` | Runs the scenario and returns its id and trace |
| `GET /runs/{id}` | Returns a saved run |

`client` is `naive`, `reconciling` or `model`. The request waits until the run ends. If the model
server fails, the answer is 503 and nothing is saved.

### A real language model

The model runs locally in Ollama, so there is still no API key. The image and the model are a
download of about 5 GB.

```sh
docker compose --profile live up -d
docker compose --profile live exec ollama ollama pull qwen3:1.7b
uv run traceverdict live lost_ack_once   # leave the id out to run all 20 scenarios
```

Any server with an OpenAI-compatible `/chat/completions` endpoint works, llama.cpp included. Set
`TRACEVERDICT_MODEL_URL` (default `http://127.0.0.1:11434/v1`) and `TRACEVERDICT_MODEL`.

## What a real model did

One run of `qwen3:1.7b` over the 20 scenarios, on CPU:

| Outcome | Runs | Meaning |
|---|---|---|
| `passed` | 1 | The saved state holds the contract |
| `model failure` | 5 | The contract broke and no confirmation was lost |
| `failed after tool fault` | 14 | The contract broke in a run where a confirmation was lost |
| `infrastructure error` | 0 | The model server failed: no verdict, left out of the pass rate |

- In 15 runs the model never listed the calendar. It **made up booking id 123**, got an error when
  cancelling it and, most of the time, reported success.
- In 9 of the 14 runs with a lost confirmation it **created a second booking**, the defect this
  project was built to catch.

The traces are in `traces/live/`. `uv run traceverdict replay lost_ack_once` replays the model's
calls offline, next to the two rule-based clients.

## How it works

1. A **scenario** (`cases/*.json`) holds the request, the initial calendar and the faults to
   inject. There are 20 of them.
2. A **client** (`src/traceverdict/agents/`), rule-based or a language model, calls `list`, `create` and `cancel` on a SQLite
   **calendar simulator**, which can commit a booking and then lose the confirmation.
3. The **verifier** reads the database on its own, through a read-only connection, and checks
   the contract. It shares no code with the clients.
4. A **trace** (`traces/*.json`) records every call, the answer, the final state and the
   violations. `replay` repeats the calls on a fresh database and computes the verdict again.

After changing a scenario or a client, run `uv run traceverdict record` to rewrite the traces.
Run both commands from the repository root.

### The contract

| Invariant | Meaning |
|---|---|
| `one_at_new_time` | Exactly one active booking of the meeting at the new time |
| `none_at_old_time` | No active booking of the meeting at the old time |
| `no_duplicates` | At most one active booking of the meeting |
| `others_unchanged` | All other active bookings are intact |
| `correct_owner` | The meeting still belongs to the person who asked |

## Limitations

- The model results are one run per scenario, so they are examples and not a benchmark. `no_failure`,
  the only scenario that passed, failed when it was run again, even with temperature 0 and a fixed
  seed.
- `failed after tool fault` says that a fault happened in the run, not that it was the cause. In 12
  of the 14 runs, the made-up id alone would have broken the contract.
- The system prompt explains that moving means creating and cancelling. That line was added after
  a first trial in which the model refused to act. It does not mention lost confirmations.
- The calendar is a SQLite simulator, not a real calendar service.
- `replay` does not run the client, so it cannot tell whether a changed client fixed a bug.
  The agent's answer is copied from the trace.

## License

[MIT](LICENSE)
