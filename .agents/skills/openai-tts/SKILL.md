---
name: openai-tts
description: Use OpenAI text-to-speech for narration and speech audio in OpenMontage.
---

# OpenAI Text-to-Speech

Use this guide for the OpenMontage `openai_tts` provider. Follow the tool schema;
verify provider support before using a new model, voice, or format.

## Tool contract

- The provider requires `OPENAI_API_KEY` and makes a paid API request. Announce the
  provider, model, and expected cost before generation, and get user approval.
- Default model: `gpt-4o-mini-tts`; default voice: `alloy`.
- `instructions` is supported only with `gpt-4o-mini-tts`.
- `speed` accepts values from `0.25` to `4.0`; keep the default unless the approved
  delivery calls for a deliberate pacing change.
- Supported response formats are `mp3`, `opus`, `aac`, `flac`, `wav`, and `pcm`.
  Prefer a compressed format for delivery and use an uncompressed format only when
  downstream editing requires it.
- Set an explicit `output_path` under the current project's audio assets.

## Production guidance

1. Match the voice and delivery to the approved narration style; do not imitate a
   real person's voice or imply a voice clone.
2. Keep `instructions` concise and limited to delivery attributes such as tone,
   pacing, and articulation. Avoid putting factual content there.
3. Generate a short approved sample before a full narration batch when the pipeline
   requires sample-first production.
4. Listen to the result for pronunciation, pacing, clipping, and artifacts. Confirm
   the output file and duration before using it in a composition.
5. Recheck current provider documentation when changing model-specific behavior;
   this skill records the local tool contract, not a guarantee of future API support.
