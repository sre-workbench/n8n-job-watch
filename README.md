# n8n-job-watch

An n8n workflow that reads public job boards every morning, scores new jobs with a small
language model that runs locally, and sends the good matches to a phone. No job data or
profile leaves the server for an AI service, and it never applies anywhere by itself.

The interesting part is not the AI. It is what surrounds it: fixed rules that correct an
unreliable small model, a test that proves the workflow equals a plain Python reference,
and a design that keeps working when a board is down or a message is refused.

## How it works

```mermaid
flowchart LR
  t["Every day 07:30"] --> s["Settings"]
  s --> h["Jobs handled before<br/>(n8n data table)"]
  h --> r["Read one source<br/>sub-workflow, once per request"]
  r --> f["Filter, drop known jobs"]
  f --> m["Score one job at a time<br/>local model (Ollama)"]
  m --> d["Decide<br/>floor, threshold, daily cap"]
  d -->|good match| n["Send to ntfy"]
  n -->|accepted| t2["Save result"]
  n -->|refused| x["Not saved,<br/>tried again tomorrow"]
  d -->|low score| t2
  d -->|above the cap| x2["Not saved,<br/>returns tomorrow"]
  d --> z["Daily summary,<br/>problems included"]
```

Sources: Greenhouse, Lever and Ashby company boards, plus Himalayas, Remotive, Arbeitnow and
Remote OK. All are public and need no key. Read each source's terms before you use it; some
ask for a link back or limit how often you may call them.

## Design decisions

| Decision | Why |
|---|---|
| Local model, `llama3.2:3b` on CPU | Private and free. On 4 virtual CPUs a job took 6 to 16 seconds, which is fine for a daily run. |
| Fixed rules around the model | The small model sometimes gives 0 to an obvious match. A clear title in the right place never scores below 75. |
| One sub-workflow run per request | A single board can be several MB. Each run returns only the matching jobs, so memory use stays low. |
| One model request at a time | Learned the hard way, see [the incident note](docs/incident-scoring-timeouts.md). |
| Save a job only after it is really handled | A refused message or a failed score is tried again the next day, and handled jobs are skipped. |
| Daily cap, best matches first | The first run would otherwise send dozens of messages. |
| `live: false` by default | A new install shows what it would send, and sends nothing. |
| Code kept in `src/`, workflows built from it | Code inside a workflow file is hard to review. CI fails when the two differ. |

## Results

- **On test data:** the n8n code and the Python reference give the same scores and the same
  alerts for every job. This runs in CI.
- **On real boards (December 2026, n8n 3.4.5):** with my own company list, 5,159 jobs read from 36 sources, 24 passed the
  filter, all 24 were scored. Of the 23 results saved, all 23 had the same score as the Python
  version. The 24th was held back by the daily cap, as designed.

## Try it

You need Docker and about 5 GB of free memory.

```bash
cd deploy
cp .env.example .env        # then fill in two long random values
docker compose up -d
docker compose exec ollama ollama pull llama3.2:3b
```

1. Copy `settings.example.json` to `settings.json`. Change the profile, the boards and the ntfy server.
2. Run `python3 build.py --settings settings.json --out build`.
3. Import both files, the sub-workflow first:

   ```bash
   for f in read-one-source job-watch; do
     docker compose cp ../build/$f.json n8n:/tmp/$f.json
     docker compose exec n8n n8n import:workflow --input=/tmp/$f.json
   done
   ```

4. In the editor, open the two ntfy steps and create a **Header Auth** credential: name
   `Authorization`, value `Bearer <token>`. Use a token that can only write to one topic.
5. Run it by hand and read **Daily summary**.
6. When you like the result, set `live` to `true` in the **Settings** step and publish both workflows.
   The daily schedule only runs after publishing.

## Tests

```bash
python3 build.py --check    # workflows/ matches src/
python3 tests/parity.py     # n8n code and Python reference agree
```

The tests need Python 3 and Node.js, but not n8n. They take the code out of the built workflow
files, so they check what n8n will really run. They do not check the connections between steps.
Those were tested by running the workflow in n8n against fake boards, with one board down, broken
answers from the model, and ntfy refusing messages.

## Limits

- The filter is made for one search: infrastructure roles, remote in Europe or hybrid in the
  Netherlands. The lists are in the settings file.
- A role that is open in only one or two named countries is dropped, because that is often a residency
  rule. Some good jobs may be missed.
- A 3B model is a rough sorter. It once gave 75 to a quantum communication job. The score decides
  what to read first, not whether to apply.

## Layout

```text
src/         code of the workflow steps
workflows/   built workflow files, ready to import
reference/   the same logic in plain Python
tests/       the parity test
deploy/      example Docker Compose setup
docs/        incident note
```

## Licence

MIT, see [LICENSE](LICENSE).
