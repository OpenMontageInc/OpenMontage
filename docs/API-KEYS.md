# API keys Montage DZ needs (and what each one unlocks)

Everything in this table goes into **GitHub → Settings → Secrets and variables →
Actions** (or a local `.env`). Only the first section is required to produce
videos; the rest unlock publishing, voice cloning and research.

---

## 1. Voice-over — no key required (open source)

The studio speaks through a **local, keyless engine** by default:

| Engine | Install | Voice | Quality |
|---|---|---|---|
| `espeak` (default) | `pip install espeakng-loader` (GPL-3.0) | built-in Arabic `ar` | intelligible, clearly synthetic |
| `piper` (optional) | a Piper Arabic model + `MONTAGE_DZ_PIPER_MODEL` | neural VITS | natural |

Pick one with `MONTAGE_DZ_VOICE_ENGINE=auto|espeak|piper`. `auto` prefers Piper
when a model is installed, then eSpeak-ng. Neither engine calls the network.

```bash
pip install espeakng-loader
python -m montage_dz produce blender          # voice-over included, zero keys
```

Optional upgrade — a hosted clone that can carry a real Algerian accent:

| Secret | Where to get it | What it unlocks | Cost |
|---|---|---|---|
| `ELEVENLABS_API_KEY` | elevenlabs.io → Profile → API keys | cloning a licensed Darja narrator for more natural delivery | Starter $6/mo; ~$0.06–0.15 per video |

When the key **and** a registered voice profile exist, the hosted clone takes over
automatically; otherwise the open-source engine is used. eSpeak-ng reads MSA
rules, so a Darija script with French loanwords (بلوتوث/بطارية) is pronounced
letter-by-letter rather than with a native accent — that is the honest trade for
zero cost and zero dependency.

## 2. Required for automatic public posting on TikTok

| Secret | Where to get it | What it unlocks |
|---|---|---|
| `TIKTOK_CLIENT_KEY` | developers.tiktok.com → your app → Credentials | OAuth app identity (used by the token helper) |
| `TIKTOK_CLIENT_SECRET` | same page | OAuth app secret |
| `TIKTOK_ACCESS_TOKEN` | produced by the OAuth flow (helper script below) | Posting on behalf of the authorized creator |
| `TIKTOK_REFRESH_TOKEN` | same flow | Keeping the token alive (24h access / 365d refresh) |
| `TIKTOK_TOKEN_EXPIRES_AT` | same flow (ISO timestamp) | The studio refuses an expired token instead of failing mid-post |
| `TIKTOK_VIDEO_PUBLIC_BASE_URL` | your own HTTPS host with a verified URL prefix | `PULL_FROM_URL` uploads (optional; `FILE_UPLOAD` needs nothing) |

**Scope needed:** `video.publish` (direct post) and/or `video.upload` (inbox draft).

**The audit is the real gate.** Until your app passes TikTok's Content Posting
API audit, every direct post is forced to `SELF_ONLY` on a private account, with a
5-creator/24h cap. The studio detects that error and falls back to an inbox draft
instead of failing. Expect a multi-day-to-two-week review; the audit form asks for
demo videos of the full consent flow.

### Getting the token (one-time, local)

```bash
# 1. Open this URL, approve, copy the ?code= value:
#    https://www.tiktok.com/v2/auth/authorize/?client_key=$TIKTOK_CLIENT_KEY
#      &scope=video.publish,video.upload&response_type=code
#      &redirect_uri=<your registered redirect>&state=dz
# 2. Exchange it:
curl -X POST https://open.tiktokapis.com/v2/oauth/token/ \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "client_key=$TIKTOK_CLIENT_KEY" -d "client_secret=$TIKTOK_CLIENT_SECRET" \
  -d "code=<CODE>" -d "grant_type=authorization_code" \
  -d "redirect_uri=<your registered redirect>"
# 3. Store access_token, refresh_token, expires_in → the secrets above.
```

Refresh with `grant_type=refresh_token` before `expires_in` elapses (the token
helper in the daily workflow does this when the refresh token is present).

## 3. Optional — better research

| Secret / tool | Why | Reality check |
|---|---|---|
| `APIFY_TOKEN` | Scraper actors for TikTok Creative Center / ad libraries when you want volume | Paid, and you must respect each site's terms; the studio never requires it |
| Meta App + `ads_read` | Meta Ad Library **API** | Only political/EU-UK commercial ads are queryable — **Algerian commercial ads are not available via API**. Use the web UI + the brief template in `docs/RESEARCH-DZ.md` |
| `PEXELS_API_KEY` / `PIXABAY_API_KEY` | Optional B-roll or music beds | Not needed: the studio renders its own footage and generates its own music |

## 4. Optional — nicer product visuals

| Secret | Unlocks |
|---|---|
| `FAL_KEY` or `GOOGLE_API_KEY` | Hero-still cleanup / background replacement before animating (OpenMontage's existing image tools) |
| `OPENAI_API_KEY` | An LLM rewrite hook for beat lines (`plan_variant(..., llm=...)`) |

Neither is required; the deterministic planner works with photos alone.

## 5. Nothing else

No Google/Jamendo/Suno/Bixby/Vidu keys are needed. Specifically:

- **Music**: generated with FFmpeg inside the studio (no licence, no key).
- **TTS alternatives**: OpenAI/Google/Azure TTS are supported by OpenMontage, but
  they cannot clone a Darja speaker — that is why ElevenLabs is the voice path.
- **Publishing elsewhere**: YouTube Shorts and Instagram Reels can reuse the same
  MP4 from `publishing/queue/`; their APIs are not wired here yet.

## 6. Where to put them

**Local:** copy `.env.example` to `.env`, or export in your shell.

**GitHub Actions:** the workflows read secrets as env vars. Minimum for full
automation:

```
ELEVENLABS_API_KEY
TIKTOK_ACCESS_TOKEN
TIKTOK_REFRESH_TOKEN      # optional but recommended
TIKTOK_CLIENT_KEY         # only if you use the refresh helper
TIKTOK_CLIENT_SECRET
```

**Never commit keys.** The repo's `.gitignore` already excludes `.env`, and
`montage_dz_data/` (voice profiles, tokens in queue metadata) is ignored too.
