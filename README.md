# TraceVerdict

A regression harness for agents that use tools. It judges a run by the **state left in the
database**, not by what the agent says it did.

[![Watch the video: Your AI Agent Says It Worked. Check the Database.](docs/video.png)](https://www.youtube.com/watch?v=fjS0ZBY9MoI)

▶ [Watch the 12-minute video](https://www.youtube.com/watch?v=fjS0ZBY9MoI): the idea, the setup and your first verdict.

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

## Requirements

| To | You need |
|---|---|
| Get the project | [git](https://git-scm.com/downloads) |
| Test, replay, benchmark, or judge your agent over MCP | [uv](https://docs.astral.sh/uv/) |
| Run a local model | [Ollama](https://ollama.com), installed or in Docker |
| Serve the HTTP API | uv, or Docker |
| Run batches | PostgreSQL, such as the one in `docker-compose.yml` |

## Run it

No network access or API key is needed after `uv sync`.

```sh
git clone https://github.com/ilucasoliveira/trace-verdict.git
cd trace-verdict
uv sync
uv run pytest -q
uv run traceverdict replay lost_ack_once
```

Output of the last command, which then prints the two recorded model runs as well:

```
naive: reproduced
  agent said: Planning moved to 11:00.
  verdict: FAIL (one_at_new_time, no_duplicates)
reconciling: reproduced
  agent said: Planning moved to 11:00.
  verdict: PASS
```

`replay` exits with 0 when the recorded run is reproduced, even if the verdict is FAIL. It
exits with 1 when the result differs from the recording, and with 2 when a trace is missing or invalid.

### Reduce a failure

`reduce` removes one call at a time, replays the rest on a fresh database and keeps the shorter
sequence while it fails for the same reason. That means exactly the same broken invariants, and the
meeting still present at the new time, or still missing from it:

```sh
uv run traceverdict reduce lost_ack_twice naive
```

```
run 1 of 1: FAIL (one_at_new_time, no_duplicates), 5 -> 3 calls
  create owner=Ana title=Planning start=2026-01-05T11:00:00
  create owner=Ana title=Planning start=2026-01-05T11:00:00
  cancel id=1
```

"Still fails" would not be enough, because doing nothing also fails: the meeting stays at the old
time. The version can also be a live one, such as `qwen3-1.7b-v2`, and `--batch` reduces every run
of that scenario in a batch. No model is called.

### Attach a failure to a pull request

`package` writes one failed run to a zip file that a reviewer can replay from a checkout:

```sh
uv run traceverdict package lost_ack_twice naive failure.zip
uv run traceverdict replay failure.zip
```

```
trace.json (naive): reproduced
  agent said: removed
  verdict: FAIL (one_at_new_time, no_duplicates)
reduced.json (naive): reproduced
  agent said: removed
  verdict: FAIL (one_at_new_time, no_duplicates)
```

The file holds the whole trace, the reduced one and `REPORT.md`, with the calendar before and after
and the calls that are needed for the failure. Names are replaced and free text is removed. With
`--batch`, it packs the first failed run and the report says how many failed. A run that passed is
refused, and so is a file that already exists.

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
uv run traceverdict live lost_ack_once   # leave the id out to run all 40 scenarios
uv run traceverdict live --prompt v2     # the other version of the system prompt
```

If `pull` cannot connect, the server is still starting: wait a few seconds and run it again. With
Ollama installed on the machine, skip the two `docker` lines and run `ollama pull qwen3:1.7b`.

Any server with an OpenAI-compatible `/chat/completions` endpoint works, llama.cpp included. Set
`TRACEVERDICT_MODEL_URL` (default `http://127.0.0.1:11434/v1`) and `TRACEVERDICT_MODEL`. Symbols in the
model name become `-` in the version name. If another model already has that version name, `live` and
`batch` stop with an error instead of mixing the two.

### An outside agent over MCP

`mcp` offers the calendar of one scenario to any agent that speaks the
[Model Context Protocol](https://modelcontextprotocol.io) over stdio. The tools, descriptions and
errors are the ones the local model gets. To call them by hand, use the MCP Inspector (needs Node.js):

```sh
npx @modelcontextprotocol/inspector uv run traceverdict mcp lost_ack_once
```

For an agent, configure the command `uv` with the arguments
`run --directory <path to this repository> traceverdict mcp lost_ack_once`, then ask it for the change
in the `request` of `cases/lost_ack_once.json`.

The run ends when the agent disconnects. The verifier then reads the database and the trace is saved
in `traces/live/mcp/`, so `replay`, `compare`, `reduce` and `package` accept the version `mcp`. Each
connection starts from a fresh calendar and replaces the previous trace of that scenario. A connection
that calls no tool saves nothing.

### Test your own agent

[`examples/mcp_agent.py`](examples/mcp_agent.py) is a complete agent in one file: a system prompt, a
model call and a tool loop over MCP. With the model of the section above running:

```sh
uv run python examples/mcp_agent.py lost_ack_once
```

It prints the task, each tool call, the answer and the verdict, such as
`verdict: FAIL (none_at_old_time, no_duplicates)`. The exit code is 0 on PASS, 1 on FAIL and 2 when
no tool call reached the calendar. A model may give a different result on each run.

To test your agent, change `PROMPT`, `ask_model` or the loop, or connect your own program as in the
section above. Then:

```sh
uv run traceverdict replay lost_ack_once   # repeats the saved run, without the model
```

The verdict is about the calendar only. A run can pass while the answer of the agent is wrong, so read
the answer too.

## Known regressions and controls

```sh
uv run traceverdict benchmark
```

```
regressions detected: 40 of 40
false alarms: 0 of 40
unstable pairs: 0
runs per pair: 5
```

A regression is a scenario run by a client with one planted defect: it creates again after a lost
confirmation, forgets to cancel, cancels another person's meeting, creates for the wrong owner or
claims success without creating. A control is the reconciling client on each scenario. The expected
invariants are written by hand in `benchmark/`. The command exits with 1 on a miss, a false alarm
or an unstable pair.

The defects were planted by the author of the verifier, so 40 of 40 does not show that it catches
any defect. The clients are rule-based, so the repeated runs only confirm that they are
deterministic.

## Compare two versions

A version is a rule-based client, or a model plus one of the system prompts in
`src/traceverdict/agents/model.py`. `compare` pairs the same scenario on both sides. It reads
recorded traces, so it works offline:

```sh
uv run traceverdict compare naive reconciling
```

```
naive -> reconciling
  fixed: 31 (accents_and_quotes, ...)
  regressed: 0
  both passed: 9 (afternoon_meeting, ...)
  both failed: 0
  unstable: 0
  unpaired: 0
```

It exits with 1 when a scenario regressed. A scenario without a verdict on one side is `unpaired`,
and a scenario that was edited between the runs is an error.

### What a real model did

Prompt `v2` is `v1` plus one sentence: after a tool error, list the calendar before trying again.
One run of `qwen3:1.7b` per scenario and prompt, on CPU:

| | `v1` | `v2` |
|---|---|---|
| Passed | 12 of 20 | 13 of 20 |
| Tokens per passed run, failed runs included | 5988 | 3746 |
| p95 latency of passed runs | 190.0 s | 60.8 s |

The pass rates look the same. The pairs do not: `v2` **fixed 6 scenarios and broke 5**.

- `v2` did what the sentence asks in 8 of the 16 runs with a lost confirmation. `v1` never did. Second
  bookings fell from 3 runs to 1.
- `v2` cancelled booking 1 in all 20 runs, even in the 6 where the meeting had another id. `v1`
  cancelled a wrong booking in 3.

**This is not evidence that one prompt is better.** An earlier session with `v1`, the same model file
and byte-identical opening requests passed only 1 of 20 scenarios and made up booking id 123 in 15 of
them (traces in commit `684400d`). The likely cause is the prompt cache of the model server, explained
below. The gap between sessions is larger than the gap between prompts, so a fair comparison needs
repeated runs.

#### Five runs per scenario

The same two prompts, five rounds of the 20 scenarios in one batch (`batch qwen-5x v1 v2 --repeat 5`):

| | `v1` | `v2` |
|---|---|---|
| Passed | 32 of 100 | 56 of 100 |
| Passed in rounds 1 to 5, of 20 | 0, 1, 9, 11, 11 | 10, 7, 13, 13, 13 |
| Tokens per passed run, failed runs included | 8893 | 5100 |
| p95 latency of passed runs | 115.4 s | 140.9 s |

By the rule of `compare`, `v2` fixed 1 scenario, regressed none, and 19 are unstable.

**The totals hide a jump.** The batch was interrupted after 82 runs and continued after the model server
had restarted:

| | `v1` | `v2` |
|---|---|---|
| Before the restart | 1 of 41 | 18 of 41 |
| After the restart | 31 of 59 | 38 of 59 |

Before it, `v1` opened 31 of its 41 runs by cancelling a made-up booking id 123, as in the earlier session
above. After it, that never happened. `v2` was ahead in every round, but the size of its lead depends on
the session.

**The cause is the prompt cache.** The model server keeps the start of the previous prompts to save time,
and what it keeps changes the answer, even with temperature 0 and a fixed seed. The same opening request
(`lost_ack_once`, `v1`), sent on purpose with different contents in the cache:

| In the cache | Answer | First tool call |
|---|---|---|
| Nothing | 721 tokens | `list` |
| This request, first sent with an empty cache | 1543 tokens | `list` |
| The start of `accents_and_quotes` | 977 tokens | none |
| This request, first sent after `accents_and_quotes` | 845 tokens | `cancel` with id 123 |

Each row came out the same at least twice. In the batch, the 31 runs that began with id 123 are exactly
the ones in the last row. The restart mattered because it emptied the cache and the batch went on from
another scenario. So the runs of a batch affect each other: these 200 are not independent samples. Why
the cached start changes the answer was not tested; rounding in the calculations is a guess.

The single-run traces are in `traces/live/`, one folder per version. `uv run traceverdict replay lost_ack_once`
replays the model's calls offline, next to the two rule-based clients.

## Run batches

Long batches are kept in PostgreSQL, so they can use several workers and survive an interruption:

```sh
docker compose --profile batch up -d
uv run traceverdict batch nightly naive reconciling --workers 4   # add v1 and v2 for the model
uv run traceverdict compare naive reconciling --batch nightly
```

Run the same command again to continue a batch. Finished runs are kept, interrupted ones start over,
and runs without a verdict are tried again. If a scenario was edited since, a batch still finishes with
the copy it saved, but refuses to add runs of it. It exits with 1 while any run has no verdict. `compare`
refuses a batch while either version has pending runs, counts the runs without a verdict, and lists the
scenarios where one version has more attempts than the other. Each worker holds a row lock during its
run. If the process dies, PostgreSQL releases the lock. The calendar of each run is still a disposable
SQLite file.

`TRACEVERDICT_DATABASE_URL` points to another database. Without one, the tests that need it are skipped.

## Telemetry and sharing

Set `OTEL_EXPORTER_OTLP_ENDPOINT` to send OpenTelemetry spans of each run, model call and tool call.
Spans hold versions, token counts, violations and error types, never names, titles or messages.

```sh
uv run traceverdict export naive shared
```

`export` writes copies of the traces to a new folder, with owners and titles replaced and free text
removed. It replays every copy and refuses to export one whose verdict changed.

## How it works

1. A **scenario** (`cases/*.json`) holds the request, the initial calendar and the faults to
   inject. There are 40 of them; the model results above used the first 20.
2. A **client** (`src/traceverdict/agents/`), rule-based or a language model, calls `list`, `create` and `cancel` on a SQLite
   **calendar simulator**, which can commit a booking and then lose the confirmation.
3. The **verifier** reads the database on its own, through a read-only connection, and checks
   the contract. It shares only the `Booking` type with the clients.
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

- The model results depend on the order of the requests, through the server's prompt cache, as shown
  above, even with temperature 0 and a fixed seed. The harness does not clear that cache between runs.
  They are examples and not a benchmark.
- The traces of the five-round batch are only in the local PostgreSQL database, not in this repository.
- `failed after tool fault` says that a fault happened in the run, not that it was the cause.
- In the single-run table, the two prompts ran one after the other, so other work on the machine may have affected the latency.
  With fewer than 20 passed runs, p95 is the slowest one.
- Exported traces keep dates, ids and scenario names. Someone with the original calendar could still
  match them to people.
- The system prompt explains that moving means creating and cancelling. That line was added after
  a first trial in which the model refused to act. `v1` does not mention lost confirmations.
- The calendar is a SQLite simulator, not a real calendar service.
- `replay` does not run the client, so it cannot tell whether a changed client fixed a bug.
  The agent's answer is copied from the trace.
- Over MCP, the harness sees only the tool calls, not the agent's answer, model or token use. Every
  outside agent is recorded as the version `mcp`. If the server process is killed before the agent
  disconnects, nothing is saved and the previous trace stays.
- `reduce` stops when no single call can be removed. A shorter sequence may still exist. It keeps
  the initial calendar and the number of lost confirmations as they were. Its time grows with the
  square of the number of calls, and `package` uses it too: 50 repeated calls took 7 seconds and 200
  took 106. The recorded runs have at most 5.
- A package proves that its calls lead to its verdict, not that an agent really made those calls. It
  is judged by the installed version of the verifier, so a later contract may give another verdict.

## License

[MIT](LICENSE)
