---
name: sync-lipsync
description: |
  Lip-sync an existing video, or make a still portrait speak, to new speech with sync. (sync.so) through `sync_lipsync`, defaulting to sync-3. Use for dubbing and localization, replacing or re-recording dialogue, and talking portraits when no local GPU is available or when Wav2Lip struggles (close-ups, profile angles, occluded mouths, long takes). Covers model choice, inputs, multi-speaker selection, duration mismatch handling, pricing, failure codes and resume after a timeout.
---

# sync. lipsync (`sync_lipsync`)

sync-3 is sync.'s current lipsync model, built by the team behind Wav2Lip. It
re-renders the mouth region of an existing take to match new speech and keeps
the speaker's identity, lighting and head motion. It also animates a single
still image. `sync_lipsync` calls the hosted sync. API; it sits next to the
local `lip_sync` (Wav2Lip) and `kling_lip_sync` tools and never replaces them
silently.

## Route and billing

| Item | Value |
|------|-------|
| Tool | `sync_lipsync` (capability `avatar`, provider `sync`) |
| Credential | `SYNC_API_KEY` from https://sync.so/settings/api-keys |
| Docs | https://sync.so/docs |
| Billing | Per output second, charged to the user's own sync. account. Price depends on plan and model. |
| Quote | `dry_run: true` returns a free quote from `POST /v2/generations/estimate` without uploading or generating. A local `audio_path` is measured with ffprobe; for an `audio_url`, pass `duration_seconds`. |
| Cost reporting | `cost_usd` is `None` with `data.cost_status: "unquoted"`; reconcile in the sync. dashboard. |

Always quote with `dry_run` and show the user the price before the first paid
run, as with any other paid tool.

## Choosing a model

| Model | Use when |
|-------|----------|
| `sync-3` (default) | Final renders, close-ups, profile or three-quarter angles, partly hidden mouths, long takes, and any still-image input. Handles expressiveness, occlusion and hard frames on its own. |
| `lipsync-2-pro` | Cheaper per second, video only, clean front-facing footage. |
| `lipsync-2` | Cheapest, video only, drafts and simple talking heads. |

Do not pass `temperature`, `occlusion_detection_enabled` or `reasoning_enabled`
in `options` with sync-3: it manages them itself, and the tool rejects them
before any paid call. They are valid for the lipsync-2 models.

## Inputs

Exactly one visual input and exactly one speech input:

- Visual: `video_path`, `video_url`, `image_path` or `image_url`. Images need sync-3.
- Speech: `audio_path` or `audio_url`. Generate speech first (for example with
  `tts_selector`); this tool does not voice scripts.
- URLs must be public `https://`. Local files are uploaded to sync. asset
  storage through presigned URLs; the API key is never sent to the upload URL.

Optional:

- `sync_mode` for audio and video of different lengths: `bounce` (default),
  `loop`, `cut_off`, `silence`, `remap`. Ignored for images. For dubbing, keep
  the dubbed audio within about 10% of the shot length and prefer `bounce`;
  use `remap` only when a small speed change is acceptable.
- `active_speaker_detection` for shots with more than one face:
  `{"auto_detect": true}`, or point at the speaker with
  `{"frame_number": 0, "coordinates": [x, y]}`. Not supported for images.
- `options` for other native API options.
- `output_path` (default `{source stem}_sync.mp4`), `job_path`, `poll_timeout`
  (default 1200 s), `poll_interval`.

## Dubbing workflow (localization-dub)

1. Cut the source into shots where one face is clearly the speaker.
2. Produce the translated audio per shot with `tts_selector` and check its length.
3. `dry_run` one shot to quote it, then confirm the budget with the user.
4. Run `sync_lipsync` per shot with `model: "sync-3"`, adding
   `active_speaker_detection` on multi-face shots.
5. Review every output: lips match the audio, the right speaker moved, and teeth,
   chin and blending look clean. Re-run only the shots that fail.

## Failures and resume

- Every submit carries an `Idempotency-Key` that is saved with the job before
  the request. If the submit times out or returns 5xx, the outcome is unknown:
  call again with `resume_job` (or the saved `job_path` contents). The same key
  replays the original generation instead of starting a second paid one. Never
  start a fresh job to get around an unknown outcome.
- Polling timeout returns `data.resume_job` with the generation id; resuming only
  polls.
- `429 concurrency_limit_reached`: wait `retryAfterSeconds`, then resume.
- `402` plan and credit errors (`insufficient_credits`,
  `generation_plan_duration_exceeded`, `free_tier_generations_exhausted`,
  `plan_feature_unavailable`) set `data.needs_user_action`. Stop and tell the user.
- `NO_OP` means nothing was lipsynced (for example, no face found) and lipsync
  was not charged. The tool reports it as a failure, never as a finished
  lipsync. Fix the input (visible face, active speaker) and try again.
- `FAILED` / `REJECTED` carry `data.error_code`. Repeating the same request will
  not help; change the input.
