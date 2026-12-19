# Background Music (`assets/bgm/`)

Place local background music MP3 tracks (for example, downloaded from Gemini Pro web or royalty-free sources) organized by mood subfolder:

```text
assets/bgm/
├── cozy-acoustic/
│   └── morning-kitchen.mp3
├── lofi-chill/
│   └── late-night-simmer.mp3
└── upbeat-kitchen/
    └── crisp-prep.mp3
```

Supported formats: `.mp3`, `.wav`, `.m4a`.
The `cooking-asmr` pipeline picks tracks from `assets/bgm/<mood>/` and mixes them with FFmpeg.
