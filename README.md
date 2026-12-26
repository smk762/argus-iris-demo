# vramstoker demo

A guided, six-scene replay of [vramstoker](https://github.com/smk762/vramstoker), a lease broker for a few mixed GPUs.
It shows the real dashboard and the decisions of the real broker, in a static page with no server and no GPU.

![The tour beside the dashboard: a batch job running, a training job queued, an interactive job granted ahead of it](docs/demo.png)

| Scene | What happens |
|---|---|
| Two jobs, one card | A reservation, a queue, and an interactive job that does not wait behind a training run |
| Trust the GPU | An idle model is evicted, and the lease waits until NVML shows the memory back |
| Anywhere it fits | Work goes to another card that serves the same target |
| When a client dies | The lease expires by itself and the next job starts |
| Alive, but not working | Heartbeats without GPU work are flagged, asked to yield, then reclaimed |
| Rehearse before you enforce | A report-only broker runs a new enforced rule beside production: it reports, refuses to act, and moves nothing |

## How it was recorded

- **Real:** the broker, its HTTP API, admission, eviction, the log lines and the dashboard, all from the `vramstoker`
  package, pinned in [pyproject.toml](pyproject.toml): a commit until 0.8.0, the first release under this name, is on PyPI. The dashboard's `app.js` and `app.css` are
  served byte for byte; `index.html` gains one stylesheet, one script, and a header chip that marks the recording.
- **Simulated:** the far side of the broker's HTTP calls ([record/world.py](record/world.py)): GPUs, models, services,
  and the clients that ask for leases. No real host, token or address is involved, and the recorder clears the
  environment before it starts.
- **Time:** scenes run on an event loop whose clock jumps to the next timer ([record/virtual.py](record/virtual.py)), so
  all six, the longest 51 minutes, record in about three seconds. Lease ids are seeded. vramstoker (and the health check it takes from
  argus-cortex) is patched only where it reads the clock and draws ids.
- **Captions:** each one is raised only after the broker has done what it describes; a scene whose story does not happen
  fails to record. CI records every scene again and fails if a committed tape would change.

In the page, time runs about four times faster than life, quiet stretches are skipped, and captions pause it. The tour's
layout puts each node's leases first. Evict and Warm answer that this is a recording.

## Run it

Needs [uv](https://docs.astral.sh/uv/).

```bash
make install   # venv, and the headless browser the tests use
make serve     # http://127.0.0.1:8200
make tape      # record the scenes again
make test
make lint
```

To move to a newer vramstoker: change the pin, `uv lock`, `make tape`, and read the captions against the new behaviour.

## Deploy

[pages.yml](.github/workflows/pages.yml) builds `out/` and uploads it to Cloudflare Pages: every `dev` commit that
passed CI goes to staging (<https://dev.argus-iris-demo.pages.dev>), and a `v*` tag goes to production (<https://vramstoker.dragonhound.dev>). It needs the
`cloudflare-pages` environment's secrets `CLOUDFLARE_API_TOKEN` (Pages: Edit) and `CLOUDFLARE_ACCOUNT_ID`, and the Pages project created once:
`npx wrangler pages project create argus-iris-demo --production-branch main`.

`web/vendor/dh/` is copied unchanged from <https://dragonhound.dev/brand/v1/>. MIT licensed.
