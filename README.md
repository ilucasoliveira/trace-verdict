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

## How it works

1. A **scenario** (`cases/*.json`) holds the request, the initial calendar and the faults to
   inject. There are 20 of them.
2. A **client** (`src/traceverdict/agents/`) calls `list`, `create` and `cancel` on a SQLite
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

- The clients are rule-based controls. No language model is evaluated yet.
- The calendar is a SQLite simulator, not a real calendar service.
- `replay` does not run the client, so it cannot tell whether a changed client fixed a bug.
  The agent's answer is copied from the trace.

## License

[MIT](LICENSE)
