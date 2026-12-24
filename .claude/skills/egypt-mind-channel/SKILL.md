---
name: egypt-mind-channel
description: |
  Channel bible and production playbook for the creator's faceless Egyptian-Arabic channel (Instagram Reels + YouTube)
  about little-known books on consciousness, psychology and anthropology (launch books: Julian Jaynes's "Bicameral Mind"
  and Ernest Becker's "The Denial of Death"). Use whenever the user works on this channel: choosing the next episode,
  researching or writing an episode script, adapting a script into Egyptian Arabic, producing an episode in OpenMontage
  with the creator's own recorded voice and Arabic captions, writing captions/hashtags, or checking the channel's
  language, honesty and sensitivity rules. Also use when the user says "the channel", "next episode", "الحلقة", or names
  Jaynes, Becker, توت عنخ آمون episode, or "مصر بترد".
---

# Egypt Mind Channel — house rules + production playbook

This skill carries everything the creator and Claude agreed in the planning session (Dec 2026), so it does not need to
be re-discussed. It **adds channel rules on top of OpenMontage — it never replaces the pipeline system.** All video
production still follows `AGENT_GUIDE.md` (Rule Zero, preflight, stage director skills, checkpoints, approval gates).

## Decisions already made — do not re-ask

| Topic | Decision |
|---|---|
| Niche | Little-known (especially in Arabic) books on consciousness, psychology, anthropology — "Itzhak Bentov-like" thinkers |
| Launch books | Julian Jaynes, *The Origin of Consciousness in the Breakdown of the Bicameral Mind* (1976) and Ernest Becker, *The Denial of Death* (1973). Chosen because no Arabic video coverage was found and both connect to ancient Egypt |
| Audience | Egyptians (Arabic-first, curious, 18–35); content is new to them |
| Language | **Egyptian Arabic (عامية مصرية)**. Workflow: English master script → creator approves → Claude *adapts* (not translates word-for-word) into Egyptian Arabic |
| On camera | **Never.** Faceless channel |
| Narration | **The creator's own recorded voice.** Do not generate TTS narration for final videos. (A TTS scratch track only if the creator asks) |
| Production tool | OpenMontage in a Claude Code **cloud** session on the fork `QruzApp/OpenMontage` |
| Platforms | Instagram Reels + YouTube Shorts (9:16, 60–90 s) first; occasional long YouTube video essays (16:9) |
| Channel identity (working) | **"مصر بترد" — Egypt answers back**: Egyptian evidence tests Western theories. Ancient Egypt is the recurring bridge |
| Episode order | Ep 1 (Tutankhamun) → Ep 3 (papyrus vs Jaynes) → Ep 7 (judges & death). Ep 1's production doubles as the technical test (own voice + Arabic captions) before more scripts are written |

Open decisions (ask when relevant, then record the answer in `channel/STATUS.md`): channel name, Arabic caption font,
music policy, posting schedule.

## Start of every session

1. Follow the repo rule: read `AGENT_GUIDE.md` first.
2. Read `channel/STATUS.md` — current state, last step done, next step. Tell the creator in one or two lines where things stand.
3. If the task is production, check OpenMontage is installed (`.venv/` and `remotion-composer/node_modules/` exist). If not,
   run the setup from the README (`make setup`). After the first successful setup in a fresh cloud container, offer to save
   it as the cloud environment's setup script so future sessions start ready (use the environment tools; the creator approves).
4. Load only the reference files the task needs (list below).

## Workflow A — write a new episode

1. Pick from `reference/episode-backlog.md` (respect the recommended order unless the creator chooses otherwise).
2. Research and verify every claim. Start from `reference/research.md` (verified facts + sources + open checks). Never
   invent quotes; quote the author only after checking the wording.
3. Write the **English master** in the exact format of `reference/script-template.md`. Save as
   `channel/episodes/<NN-slug>/script-en.md`. Present it; wait for approval.
4. Adapt into **Egyptian Arabic** following `reference/channel-bible.md` (language rules + glossary). Save as
   `script-ar.md` with caption + hashtags. Explain notable adaptation choices in 2–3 bullets.
5. Run the sensitivity checklist in `reference/channel-bible.md`. Fill the "Fact-check before recording" block.
6. Update `channel/STATUS.md` and the episode's status in `reference/episode-backlog.md`; commit and push to the
   working branch (ask before pushing if the creator hasn't asked for it this session).

## Workflow B — produce an episode in OpenMontage

Follow `reference/production.md`. In short: normal OpenMontage pipeline (usually `animated-explainer`), but
- the approved `script-ar.md` is the script — convert it into the pipeline's `script` artifact, do not rewrite it;
- narration = the creator's recording (attached in chat or uploaded to `channel/recordings/`), processed and transcribed
  (`transcriber`, `language: "ar"`) for timings; **caption words come from the script text**, timings from the recording;
- captions right-to-left (`CaptionOverlay` `direction: "rtl"`) with an Arabic font loaded via `@remotion/google-fonts`;
- visuals from open/licensed sources with credits; no film/TV clips; AI images only with approval and never passed off
  as real artifacts;
- the cloud container is temporary: deliver `renders/final.mp4` to the creator in chat as soon as it passes review.

## Hard rules (summary — details in `reference/channel-bible.md`)

- Egyptian colloquial, spoken style; never stiff MSA narration. Never call the *ka* "القرين".
- Every episode states the theory's scholarly status honestly ("أغلب العلماء رافضين النظرية دي" etc.); anecdotes are marked "بيقولوا".
- Religion: never apply Jaynes's "voices of the gods" to prophets, revelation or living religions — ancient polytheistic
  cultures only. Present Becker's view of religion as his opinion. No fortune-telling formats, no jinn/qareen talk, no fate debates.
- Mental health: no stigma, no diagnosis; handle voices/suicide themes carefully.
- Avoid: current politics, the Port Said stadium tragedy and ultras politics, psychedelic-centred books, Israel-related
  figures unless the creator decides otherwise.
- Copyright: short quotes only, no reading/translating whole pages, credit image licenses.

## Reference files

| File | Read when |
|---|---|
| `reference/channel-bible.md` | Writing or adapting any script; checking tone, language, glossary, sensitivity |
| `reference/script-template.md` | Writing any script (exact layout, reading marks, timing, caption block) |
| `reference/episode-backlog.md` | Choosing the next episode; format library and pipeline mapping |
| `reference/research.md` | Researching an episode; verified facts and sources; Arabic-coverage findings; later book candidates |
| `reference/production.md` | Producing an episode in OpenMontage (own voice, Arabic captions, visuals, cloud notes) |
| `channel/STATUS.md` | Every session start and end |
| `channel/episodes/<NN-slug>/` | Approved scripts per episode |
