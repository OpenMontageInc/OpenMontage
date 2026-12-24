# Backlot — the living storyboard

A read-only local board that shows a production happening: pipeline stages
lighting up, the script as a screenplay page, the scene plan as a filmstrip
that fills in as assets generate, decisions, spend, and activity — all
derived from what the pipeline already writes to `projects/<id>/`.

```bash
python -m backlot open <project-id>   # start server if needed + open browser
python -m backlot open                # library view (all projects)
python -m backlot serve --port 4750   # run the server in the foreground

# Mount below a reverse-proxy prefix instead of the root:
python -m backlot serve --port 4750 --base-path /openmontage
```

Backlot binds to `127.0.0.1` and accepts HTTP requests only for `127.0.0.1`
or `localhost`, on the selected port. Other `Host` headers receive HTTP 400
to protect local project data from DNS rebinding.

## How it stays live

No agent involvement. A `watchfiles` watcher on `projects/` publishes change
notifications over SSE; the browser refetches board state. State sources:

| Board element | Disk source |
|---|---|
| identity / rail order | `project.json` + `pipeline_defs/<type>.yaml` |
| stage states, gates, versions | `checkpoint_<stage>.json` + `history/` |
| script card / modal | `artifacts/script.json` |
| filmstrip cards | `scene_plan × script × asset_manifest` join |
| generating shimmer, activity | `events.jsonl` (written by `BaseTool` instrumentation) |
| cost meter | checkpoint `cost_snapshot` |
| renders | `renders/*.mp4` (+ root-level mp4 heuristic) |

Projects without checkpoints degrade gracefully to a "what the watcher
found" view — media, snapshots, renders.

**Replay**: a completed run can be scrubbed end-to-end (▶ REPLAY RUN on the
board) — reconstructed from checkpoint history and event timestamps.

Try it without a real production:

```bash
python scripts/backlot_simulate_run.py          # live demo run (~1 min)
python -m backlot open backlot-demo-run
```

## Serving under a path prefix

Backlot can be exposed at a subpath such as `/openmontage/` instead of the
deployment root. The default remains the root path, so existing local usage is
unchanged.

Set the path prefix with `--base-path` or `BACKLOT_BASE_PATH`:

```bash
python -m backlot serve --port 4750 --base-path /openmontage

# equivalent, using the environment variable
BACKLOT_BASE_PATH=/openmontage python -m backlot serve --port 4750
```

`python -m backlot open --base-path /openmontage` uses the same prefix when it
starts the server and when it prints or opens the browser URL. A trailing
slash is normalized away.

The prefix must be a clean URL path: it may only contain URL-unreserved path
segments (`A-Z`, `a-z`, `0-9`, `.`, `_`, `~`, `-`). Values containing an empty
segment (`//`), `.`/`..` segments, whitespace or control characters, quotes,
backslashes, `?`, `#`, or `%` are rejected, as are prefixes whose first
segment collides with Backlot's own routes (`/api`, `/ui`, `/media`, `/thumb`,
`/p`). Validation is shared by the server and the CLI, and an invalid value
fails with a clear error instead of producing an unsafe URL.

The server injects the prefix into the page as
`<meta name="backlot-base-path">`; the UI builds its API, media, thumbnail,
project-page, and library links from it. The server accepts both the prefixed
URLs (`/openmontage/api/...`) and the root-relative URLs it sees when the proxy
strips the prefix (`/api/...`), so either proxy style works. Generated
redirects keep the prefix. No response rewriting (for example, Nginx
`sub_filter`) is required.

Example Nginx configuration (prefix stripped before forwarding):

```nginx
location = /openmontage {
    return 301 /openmontage/;
}

location /openmontage/ {
    proxy_pass http://127.0.0.1:4750/;
    proxy_http_version 1.1;
    proxy_set_header Host 127.0.0.1;
    proxy_buffering off;
    proxy_read_timeout 3600s;
}
```

A request to `/openmontage` (without the trailing slash) redirects to
`/openmontage/` in both the application and the example above. The example
keeps the prefix out of the upstream request; a prefix-preserving
`proxy_pass http://127.0.0.1:4750;` (no trailing slash) works too.

Host validation still applies: the proxy must send `Host: 127.0.0.1` or
`Host: localhost` (the set of hosts Backlot accepts to prevent DNS rebinding).
Because Backlot is a long-lived SSE page, keep proxy buffering off for the
`/api/.../events` responses.

> **Security:** Backlot has no built-in authentication. The Host allowlist is
> only a DNS-rebinding protection, not access control. If the board is exposed
> beyond localhost, require authentication at the reverse proxy, use TLS, and
> restrict access by IP/network as appropriate. Do not expose it directly to
> the public internet.

### Migrating from a `sub_filter` workaround

If a deployment currently rewrites Backlot responses at the proxy (for example
with Nginx `sub_filter`), move to the base-path setting instead of combining
the two:

1. Set the same public prefix with `--base-path /openmontage` or
   `BACKLOT_BASE_PATH=/openmontage`, then restart Backlot.
2. Remove the `sub_filter` rules that add the prefix to Backlot's `/api/`,
   `/ui/`, `/p/`, `/media/`, and `/thumb/` URLs, and reload the proxy. Leaving
   them in place while using the base-path setting can double the prefix
   (`/openmontage/openmontage/...`).
3. Hard-refresh the page and confirm that the library, a project page, media,
   thumbnails, and the SSE feed all load from the single prefix.

## Series

Several projects can be episodes of one show. Add an optional `series` label
to each episode's `project.json` (or pass `series=` to
`lib.checkpoint.init_project`). Folders stay flat in `projects/`; nothing moves.

```json
{ "title": "Episode 3: The Heist", "pipeline_type": "animation", "series": "my-show" }
```

- The library shows one card per series next to the loose projects.
- `/?series=my-show` opens the series: the usual project grid, filtered, with
  links back to the library and to the series list (`/?view=series`).
- An episode's board links back to its series.

Projects without `series` (including older projects with no `project.json`)
show as loose cards, exactly as before.

Design doc: `internal/design/LIVING_STORYBOARD.md`.
