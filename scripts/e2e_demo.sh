#!/usr/bin/env bash
# scripts/e2e_demo.sh <project-id>
#
# Сквозной тест без ключей (P0.4).
# Собирает 30–45-секундное видео от темы до renders/final.mp4 только бесплатным
# путём (озвучка edge-tts, видеокарта FFmpeg, открытые карточки).
# Без Kaggle и платных ключей.
#
# Этапы:
#   1. Создаёт projects/<id>/ (artifacts/, assets/audio/, assets/video/, renders/)
#   2. Генерирует brief/script placeholder (ниша не выбрана — плейсхолдер)
#   3. Озвучка через edge_tts (ru, бесплатно) → assets/audio/narration.wav
#   4. Видео через FFmpeg testsrc2 (локально, бесплатно) → assets/video/main.mp4
#   5. Сборка renders/final.mp4 (видео + аудио через ffmpeg)
#   6. Пишет artifacts/asset_manifest.json с происхождением (origin: local/free)
#   7. Запускает scripts/qa_check.py <id> — ожидается pass
#   8. Подменяет ассет (чёрные кадры) — qa_check должен дать fail
#
# Выходной код: 0 если весь сценарий отработал верно.

set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Использование: $0 <project-id>" >&2
  exit 2
fi

PROJECT_ID="$1"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Предпочитать .venv репозитория, если есть.
PY="$(command -v python3 || command -v python)"
if [ -x "${REPO_ROOT}/.venv/bin/python" ]; then
  PY="${REPO_ROOT}/.venv/bin/python"
fi

PROJECT_DIR="projects/${PROJECT_ID}"
AUDIO_DIR="${PROJECT_DIR}/assets/audio"
VIDEO_DIR="${PROJECT_DIR}/assets/video"
RENDER_DIR="${PROJECT_DIR}/renders"
ARTIFACT_DIR="${PROJECT_DIR}/artifacts"

DURATION_SECONDS=35
WIDTH=640
HEIGHT=360

echo "===== e2e_demo: ${PROJECT_ID} ====="

# --- 1. Структура проекта ---
mkdir -p "$AUDIO_DIR" "$VIDEO_DIR" "$RENDER_DIR" "$ARTIFACT_DIR"

# --- 2. Brief / script placeholder (ниша = плейсхолдер) ---
cat > "${ARTIFACT_DIR}/brief.yaml" <<'EOF'
topic_id: __PROJECT_ID__
title: "[ПЛЕЙСХОЛДЕР] Е2е демо без ключей"
language: ru
duration: __DURATION_SECONDS__s
format: shorts
platform: local
niche:
  id: "[ПЛЕЙСХОЛДЕР] ниша не выбрана"
  description: "нишевой плейбук не писать"
pipeline: animated-explainer
status: completed
EOF
sed -i "s/__PROJECT_ID__/${PROJECT_ID}/g; s/__DURATION_SECONDS__/${DURATION_SECONDS}/g" "${ARTIFACT_DIR}/brief.yaml"

cat > "${ARTIFACT_DIR}/script.yaml" <<'EOF'
project_id: __PROJECT_ID__
language: ru
duration_seconds: __DURATION_SECONDS__
sections:
  - id: intro
    text: "Привет. Это сквозное демо фабрики видео без платных ключей."
    start: 0
    end: 10
  - id: middle
    text: "Озвучка через edge-tts, видео через FFmpeg, проверка через qa_check."
    start: 10
    end: 25
  - id: outro
    text: "Ниша не выбрана. Все ассеты — локальные или бесплатные."
    start: 25
    end: __DURATION_SECONDS__
EOF
sed -i "s/__PROJECT_ID__/${PROJECT_ID}/g; s/__DURATION_SECONDS__/${DURATION_SECONDS}/g" "${ARTIFACT_DIR}/script.yaml"

echo "  [1/7] brief + script записаны"

# --- 3. Озвучка через edge_tts (бесплатно, без ключа) ---
NARRATION="${AUDIO_DIR}/narration.wav"
SCRIPT_TEXT="Привет. Это сквозное демо фабрики видео без платных ключей. Озвучка через edge-tts, видео через FFmpeg, проверка через qa_check. Ниша не выбрана. Все ассеты локальные или бесплатные."
SCRIPT_FILE="${ARTIFACT_DIR}/script_narration.txt"
printf '%s' "$SCRIPT_TEXT" > "$SCRIPT_FILE"

# Вспомогательный Python-скрипт для edge-tts.
cat > "${ARTIFACT_DIR}/tts_run.py" <<'PYEOF'
import sys
sys.path.insert(0, "__REPO_ROOT__")
from tools.audio.edge_tts import EdgeTTS
from pathlib import Path

tool = EdgeTTS()
text = Path("__SCRIPT_FILE__").read_text(encoding="utf-8")
r = tool.execute({
    "text": text,
    "language": "ru",
    "voice": "ru-RU-DmitryNeural",
    "output_path": "__NARRATION__",
    "pitch": "+0Hz",
})
if not r.success:
    print("edge_tts failed:", r.error, file=sys.stderr)
    sys.exit(1)
print("edge_tts OK:", r.data["output"], "words=", r.data.get("word_count"))
PYEOF
sed -i \
  -e "s#__REPO_ROOT__#${REPO_ROOT}#g" \
  -e "s#__SCRIPT_FILE__#${SCRIPT_FILE}#g" \
  -e "s#__NARRATION__#${NARRATION}#g" \
  "${ARTIFACT_DIR}/tts_run.py"

"$PY" "${ARTIFACT_DIR}/tts_run.py" || { echo "  [3/7] edge_tts ОШИБКА" >&2; exit 1; }

echo "  [2/7] озвучка edge_tts → ${NARRATION}"

# --- 4. Видео через FFmpeg testsrc2 (локально, бесплатно) ---
RAW_VIDEO="${VIDEO_DIR}/main.mp4"
ffmpeg -y -hide_banner -loglevel error \
  -f lavfi -i "testsrc2=duration=${DURATION_SECONDS}:size=${WIDTH}x${HEIGHT}:rate=24" \
  -f lavfi -i "anoisesrc=duration=${DURATION_SECONDS}:sample_rate=44100" \
  -c:v libx264 -c:a aac -shortest \
  "$RAW_VIDEO" >/dev/null 2>&1 || { echo "  [4/7] ffmpeg видео ОШИБКА" >&2; exit 1; }

echo "  [3/7] видео FFmpeg → ${RAW_VIDEO}"

# --- 5. Сборка renders/final.mp4 (видео + аудио) ---
FINAL="${RENDER_DIR}/final.mp4"
ffmpeg -y -hide_banner -loglevel error \
  -i "$RAW_VIDEO" -i "$NARRATION" \
  -c:v copy -c:a aac -shortest \
  "$FINAL" >/dev/null 2>&1 || { echo "  [5/7] ffmpeg мьюкс ОШИБКА" >&2; exit 1; }

echo "  [4/7] final.mp4 → ${FINAL}"

# --- 6. asset_manifest.json с происхождением (origin: local/free) ---
cat > "${ARTIFACT_DIR}/gen_manifest.py" <<'PYEOF'
import json, sys

manifest = {
    "version": "1.0",
    "expected_source": "local",
    "assets": [
        {
            "id": "audio-1",
            "type": "narration",
            "path": "__NARRATION_REL__",
            "source_tool": "edge_tts",
            "scene_id": "intro",
            "provider": "edge_tts",
            "model": "ru-RU-DmitryNeural",
            "origin": "local",
            "mock": False,
            "generation_summary": "Бесплатный edge-tts (Microsoft Edge TTS), язык ru, без API-ключа"
        },
        {
            "id": "video-1",
            "type": "video",
            "path": "__VIDEO_REL__",
            "source_tool": "ffmpeg",
            "scene_id": "intro",
            "provider": "ffmpeg",
            "model": "testsrc2",
            "origin": "local",
            "mock": False,
            "generation_summary": "Локальная видеокарта FFmpeg testsrc2, без Kaggle и платных ключей"
        }
    ],
    "metadata": {
        "project_id": "__PROJECT_ID__",
        "duration_seconds": __DURATION_SECONDS__,
        "resolution": "__WIDTH__x__HEIGHT__",
        "niche": "плейсхолдер (не выбрана)"
    }
}

with open("__MANIFEST_PATH__", "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
print("manifest written:", "__MANIFEST_PATH__")
PYEOF

sed -i \
  -e "s#__NARRATION_REL__#assets/audio/narration.wav#g" \
  -e "s#__VIDEO_REL__#assets/video/main.mp4#g" \
  -e "s#__PROJECT_ID__#${PROJECT_ID}#g" \
  -e "s#__DURATION_SECONDS__#${DURATION_SECONDS}#g" \
  -e "s#__WIDTH__#${WIDTH}#g" \
  -e "s#__HEIGHT__#${HEIGHT}#g" \
  -e "s#__MANIFEST_PATH__#${ARTIFACT_DIR}/asset_manifest.json#g" \
  "${ARTIFACT_DIR}/gen_manifest.py"

"$PY" "${ARTIFACT_DIR}/gen_manifest.py" || { echo "  [6/7] генерация манифеста ОШИБКА" >&2; exit 1; }

echo "  [5/7] asset_manifest.json записан (expected_source: local)"

# --- 7. qa_check.py — ожидается pass ---
echo "  [6/7] запуск qa_check.py (ожидается pass) ..."
set +e
"$PY" scripts/qa_check.py "$PROJECT_ID" > /tmp/e2e_qa_pass.txt 2>&1
QA_RC=$?
set -e
cat /tmp/e2e_qa_pass.txt
if [ $QA_RC -ne 0 ]; then
  echo "  [6/7] qa_check НЕ прошёл на валидном проекте (rc=$QA_RC)" >&2
  exit 1
fi
echo "  [6/7] qa_check: PASS"

# --- 8. Подмена ассета — qa_check должен дать fail ---
echo "  [7/7] подмена видео на чёрные кадры (ожидается fail) ..."
ffmpeg -y -hide_banner -loglevel error \
  -f lavfi -i "color=c=black:size=${WIDTH}x${HEIGHT}:duration=${DURATION_SECONDS}:rate=24" \
  -c:v libx264 -an "$RAW_VIDEO" >/dev/null 2>&1 || { echo "  чёрное видео ОШИБКА" >&2; exit 1; }

# Пересобираем final.mp4 из чёрного видео + аудио, чтобы qa_check обнаружил подмену
ffmpeg -y -hide_banner -loglevel error \
  -i "$RAW_VIDEO" -i "$NARRATION" \
  -c:v copy -c:a aac -shortest \
  "$FINAL" >/dev/null 2>&1 || { echo "  пересборка final.mp4 ОШИБКА" >&2; exit 1; }

set +e
"$PY" scripts/qa_check.py "$PROJECT_ID" > /tmp/e2e_qa_fail.txt 2>&1
QA_RC2=$?
set -e
cat /tmp/e2e_qa_fail.txt
if [ $QA_RC2 -eq 0 ]; then
  echo "  [7/7] qa_check НЕ обнаружил подмену (ожидался fail)" >&2
  exit 1
fi
echo "  [7/7] qa_check: FAIL на подменённом ассете (как и требуется)"

# Восстанавливаем валидное видео (чтобы проект остался в рабочем состоянии)
ffmpeg -y -hide_banner -loglevel error \
  -f lavfi -i "testsrc2=duration=${DURATION_SECONDS}:size=${WIDTH}x${HEIGHT}:rate=24" \
  -c:v libx264 -an "$RAW_VIDEO" >/dev/null 2>&1

echo
echo "===== e2e_demo ${PROJECT_ID}: ГОТОВ (pass на валидном, fail на подмене) ====="
