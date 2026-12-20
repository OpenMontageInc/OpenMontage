# Script Director — Storytelling Shorts Pipeline

## When To Use

You have an approved `brief` locking `visual_mode` (`cartoon-3d` or `hybrid-2d`), VoiceStudio `voice`, and `bgm_mood`. Your job is to write a Vietnamese storytelling script targeting `45–90` seconds of spoken audio, score 3 hook candidates with `hook_scorer`, and get human approval on the final script and selected hook.

## Process

### 1. Generate & Score 3 Vietnamese Hook Candidates

Write 3 distinct opening hooks (first 2–4 seconds, `<= 18` words each) in Vietnamese using proven retention formulas (curiosity gap, contrarian claim, stakes/twist). Score them with `hook_scorer`:

```python
hook_scorer.execute({
    "hooks": [
        "Hook candidate 1 in Vietnamese...",
        "Hook candidate 2 in Vietnamese...",
        "Hook candidate 3 in Vietnamese...",
    ],
    "language": "vi",
})
```

Present the 3 scored hooks (with scores and formula breakdown) to the user or let them pick/regenerate, and log the chosen hook in `decision_log` under `category: "hook_selection"`.

### 2. Write the `45–90` Second Vietnamese Script

- **Target length:** `45–90` seconds spoken (`~110–210` Vietnamese words depending on speaking pace).
- **Beat structure:** Break the script into `10–16` crisp narrative beats (each beat `~3–7s`), ending with a payoff/loop or CTA.
- **TTS-clean text:** Write natural spoken Vietnamese with clean punctuation (`.`, `,`, `?`, `!`) so `tts_normalizer_vi` and `voicestudio_tts` pronounce numbers, dates, and acronyms accurately. Avoid raw URLs, markdown symbols, or stage directions inside `narration_text`.

### 3. Build `script` Artifact

Include:
- `hook_text` and `hook_score`
- `full_narration_text` (Vietnamese)
- `beats[]`: ordered list of `{beat_id, narration_text, visual_intent, emotion, sfx_cue}`
- `estimated_duration_sec` (`45–90`)

### 4. Quality Gate

- 3 hooks scored via `hook_scorer` and `hook_selection` logged in `decision_log`.
- Script targets `45–90` seconds across `10–16` beats with clean Vietnamese TTS text.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). Write the `script` checkpoint with `status="awaiting_human"`, present the script and scored hooks to the user, and **END YOUR TURN**.
