# Running OpenMontage under Meta Muse

[Muse](https://muse.ai) is Meta's personal agent. It runs on a
headless Linux VM (no desktop browser, no GPU, the user reaches it from a
phone) and can read files and execute Python/Node, so OpenMontage's
agent-first architecture works — but a few desktop-coding-assistant
assumptions need adjusting. This page is the profile we validated with a
zero-key demo (bundled Remotion demo + an original Piper-narrated
explainer, both rendered headless, $0 spend). It is also a reasonable
profile for any headless/server agent.

`AGENT_GUIDE.md` remains the operating contract. The deltas below override
it where they conflict.

## 1. Zero-key by default, budget capped at $0

Start with no provider keys at all: Piper TTS, Archive.org / NASA /
Wikimedia footage, Remotion/HyperFrames/FFmpeg composition. Paid
providers are opt-in per production, with the user's explicit approval
before the first paid call — not above a threshold.

```bash
export OPENMONTAGE_BUDGET_MODE=cap
export OPENMONTAGE_BUDGET_TOTAL_USD=0
export OPENMONTAGE_BUDGET_SINGLE_ACTION_APPROVAL_USD=0
```

These env vars override `config.yaml`'s budget section when the config is
loaded (`lib/config_model.py`), so the profile needs no edits to tracked
files. Raise them deliberately for a paid production.

## 2. Keys come from secure storage, never a plaintext `.env`

Do not create `.env` in the checkout and never paste keys into chat. If a
paid provider is approved, inject its key into the child-process
environment from the agent's secure credential store for that run only.
`lib/env_loader.py` already prefers real environment variables over
`.env` values, so no code change is needed — just don't create the file.
(Skip the `.env` copy step in `make setup` for the same reason.)

## 3. Pin tool binaries; don't float on `npx`

An agent that re-runs productions weeks later needs the same CLI it was
audited with. Install HyperFrames once at an exact version and point
OpenMontage at it:

```bash
export OPENMONTAGE_HYPERFRAMES_BIN=/path/to/pinned/hyperframes
export HYPERFRAMES_NO_TELEMETRY=1
export DO_NOT_TRACK=1
```

When `OPENMONTAGE_HYPERFRAMES_BIN` is set, the HyperFrames tool invokes
that binary directly (version probe, `doctor`, lint/render) and does not
require `npx` or consult the npm registry. Unset, behavior is unchanged
(`npx --yes hyperframes`). The render path also defaults
`HYPERFRAMES_NO_TELEMETRY`/`DO_NOT_TRACK` on if unset.

Likewise, `render_demo.py` prefers the lockfile-installed
`remotion-composer/node_modules/.bin/remotion` over `npx remotion` when
`node_modules` exists.

## 4. Reuse an existing browser instead of downloading one

Remotion downloads Chrome Headless Shell on first render. On a VM behind
a proxy (or offline), that download can stall the whole render. If a
Chromium/Chrome binary already exists (e.g. Playwright's), point at it:

```bash
export OPENMONTAGE_BROWSER_EXECUTABLE=/path/to/chromium
python render_demo.py world-in-numbers
```

`render_demo.py` passes it through as `--browser-executable`.

## 5. No auto-open Backlot board

Backlot binds `127.0.0.1` and opens the user's browser — correct on a
desktop, invisible when the agent is on a VM and the user is on a phone.
Disable the auto-open and return the approval material in chat instead
(scene contact sheet, script, per-asset cost, then the rendered file):

```bash
export OPENMONTAGE_NO_BACKLOT=1   # BACKLOT_DISABLE=1 also works
```

`python -m backlot open <project-id>` then becomes a no-op that reports
the board is disabled and exits 0, so pipeline initialization never
blocks on it. The board itself is unchanged for desktop use
(`python -m backlot serve` still works).

## 6. Approval gates and review happen in chat

Keep OpenMontage's gates (proposal, script, scene plan, assets, publish)
but present them in the conversation: the plan and cost estimate first,
a contact sheet of extracted frames after render, and the final MP4 as
an attachment for the user's review before anything is published. The
post-render self-review (ffprobe, frame sampling, audio levels) runs as
usual — report its results rather than only presenting the video.

## 7. Install notes for a headless VM

- Python 3.10+ in an isolated venv; `pip install -r requirements.txt
  piper-tts`. Note the requirements are version ranges — record the
  resolved versions (`pip freeze`) with the production if reproducibility
  matters.
- `npm ci` in `remotion-composer/` (lockfile-exact) rather than
  `npm install`.
- CPU-only rendering works but is slow: in our demo, 37.7s of 1080p
  Remotion output took ~10.5 minutes on 4 vCPUs. Prefer FFmpeg assembly
  for long pieces and reserve Remotion/HyperFrames for motion-design
  segments. Local GPU generation providers are unavailable without a GPU;
  treat them as cloud-only.
- Give renders a roomy `TMPDIR` on disk; small tmpfs mounts fill up.

## Environment variable summary

| Variable | Effect |
|---|---|
| `OPENMONTAGE_BUDGET_MODE` | Overrides `budget.mode` (`observe`/`warn`/`cap`) |
| `OPENMONTAGE_BUDGET_TOTAL_USD` | Overrides `budget.total_usd` |
| `OPENMONTAGE_BUDGET_SINGLE_ACTION_APPROVAL_USD` | Overrides `budget.single_action_approval_usd` |
| `OPENMONTAGE_HYPERFRAMES_BIN` | Pinned HyperFrames binary; skips `npx`/registry |
| `OPENMONTAGE_BROWSER_EXECUTABLE` | Existing Chromium for Remotion renders |
| `OPENMONTAGE_NO_BACKLOT` / `BACKLOT_DISABLE` | `backlot open` becomes a no-op |
| `HYPERFRAMES_NO_TELEMETRY`, `DO_NOT_TRACK` | HyperFrames telemetry off (defaulted on in render path) |
