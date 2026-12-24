"""Shared helpers for Video Director formats.

Provides frame capture and ffmpeg assembly used by every format handler.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

# Frame rate used for the intermediate PNG screenshot sequence.
FRAME_RATE = 10

# Hide Playwright browser launches behind this env var when we only want a
# headless static capture (no animation). Set by the runner when the brief is
# Markdown-only (progressive / webgl pass).
PLAYWRIGHT_ARGS = [
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--enable-webgl",
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
]


def capture_html_frames(
    html_path: Path,
    out_dir: Path,
    duration_s: int,
    width: int,
    height: int,
    fps: int = FRAME_RATE,
    require_webgl: bool = False,
) -> list[Path]:
    """Capture the generated HTML at deterministic animation timestamps.

    Playwright's sync API must run outside an asyncio event loop; callers should
    use ``asyncio.to_thread``. Driving requestAnimationFrame with an explicit
    clock avoids capturing the page before its animation has produced frames.
    """
    import base64
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    out_dir.chmod(0o700)
    for old in out_dir.glob("frame_*.png"):
        old.unlink(missing_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=PLAYWRIGHT_ARGS)
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page_errors: list[str] = []
            page.on("pageerror", lambda error: page_errors.append(str(error)[:300]))
            session = page.context.new_cdp_session(page)
            page.add_init_script("""(() => {
              const callbacks = new Map(); let nextId = 1;
              window.requestAnimationFrame = (callback) => { const id = nextId++; callbacks.set(id, callback); return id; };
              window.cancelAnimationFrame = (id) => callbacks.delete(id);
              window.__videoDirectorStep = (time) => {
                const batch = [...callbacks.entries()]; callbacks.clear();
                for (const [, callback] of batch) callback(time);
              };
            })();""")
            page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(100)
            if page.evaluate("() => '__videoDirectorReady' in window"):
                page.wait_for_function(
                    "() => window.__videoDirectorReady === true",
                    timeout=90000,
                )
                render_error = page.evaluate("() => window.__videoDirectorError || ''")
                if render_error:
                    raise RuntimeError(f"Chuẩn bị ảnh cảnh thất bại: {render_error}")
            if require_webgl:
                has_context = page.evaluate("""() => [...document.querySelectorAll('canvas')].some(canvas => {
                  const gl = canvas.getContext('webgl2') || canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
                  return !!gl && !gl.isContextLost();
                })""")
                if not has_context:
                    raise RuntimeError("Trang 3D không khởi tạo được WebGL thật; từ chối xuất video giả.")
            total_frames = max(int(duration_s * fps), 1)
            for index in range(total_frames):
                page.evaluate("time => window.__videoDirectorStep(time)", index * 1000 / fps)
                shot = session.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
                (out_dir / f"frame_{index:04d}.png").write_bytes(base64.b64decode(shot["data"]))
            session.detach()
        finally:
            browser.close()
    frames = sorted(out_dir.glob("frame_*.png"))
    if page_errors:
        raise RuntimeError("Lỗi JavaScript khi render: " + " | ".join(page_errors[-3:]))
    validate_frames(frames)
    return frames


def validate_frames(frames: list[Path]) -> None:
    """Reject missing, unreadable, mostly blank, or wholly frozen frame sequences."""
    if len(frames) < 2:
        raise RuntimeError("Renderer không tạo đủ frame để xuất video.")
    try:
        from PIL import Image, ImageChops, ImageStat

        indexes = sorted({0, len(frames) // 4, len(frames) // 2, 3 * len(frames) // 4, len(frames) - 1})
        sampled = []
        active_ratios = []
        extreme_blank = 0
        for index in indexes:
            frame = frames[index]
            if not frame.is_file() or frame.stat().st_size < 512:
                raise RuntimeError(f"Frame bị thiếu hoặc rỗng: {frame.name}")
            with Image.open(frame) as image:
                image = image.convert("RGB")
                mean = sum(ImageStat.Stat(image).mean) / 3
                spread = max(high - low for low, high in image.getextrema())
                # Branding and captions can make an otherwise black frame look
                # non-zero. Measure scene content in the central picture area,
                # excluding the fixed header, border, and lower caption band.
                preview = image.resize((96, 96))
                content = preview.crop((5, 12, 91, 82))
                pixels = content.get_flattened_data()
                active = sum(
                    1 for red, green, blue in pixels
                    if max(red, green, blue) >= 40
                    and (min(red, green, blue) >= 32 or max(red, green, blue) - min(red, green, blue) >= 28)
                ) / len(pixels)
                active_ratios.append(active)
                if mean < 3 or (mean < 10 and spread < 8):
                    extreme_blank += 1
                sampled.append(preview.resize((64, 64)))
        mostly_blank = sum(ratio < 0.025 for ratio in active_ratios)
        if extreme_blank > len(active_ratios) // 2 or mostly_blank > len(active_ratios) // 2:
            raise RuntimeError("Video gần như chỉ có nền trống hoặc một dải chữ/logo; chưa có hình minh họa đủ lớn để nghiệm thu.")
        motion = max(
            sum(ImageStat.Stat(ImageChops.difference(sampled[0], other)).mean) / 3
            for other in sampled[1:]
        )
        if motion < 0.35:
            raise RuntimeError("Các frame gần như giống hệt nhau; animation không chạy hoặc không bám timeline.")
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Không kiểm tra được chất lượng frame: {exc}") from exc


def validate_video_output(output_path: str | os.PathLike, expected_duration_s: int) -> None:
    """Require a readable MP4 with a video stream and expected duration."""
    import json

    path = Path(output_path)
    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError("FFmpeg không tạo được file MP4 hợp lệ.")
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode:
        raise RuntimeError(f"ffprobe không đọc được MP4: {proc.stderr[-500:]}")
    data = json.loads(proc.stdout or "{}")
    video = next((stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"), None)
    duration = float(data.get("format", {}).get("duration", 0) or 0)
    if not video or not video.get("width") or not video.get("height"):
        raise RuntimeError("MP4 không có luồng hình ảnh hợp lệ.")
    if duration < max(1.0, expected_duration_s * 0.8):
        raise RuntimeError(f"MP4 quá ngắn ({duration:.2f}s, cần khoảng {expected_duration_s}s).")


def ffmpeg_assemble(frame_pattern: str, output_path: str | os.PathLike, duration_s: int) -> str:
    """Assemble a sequence of PNG frames into an MP4.

    Args:
        frame_pattern: glob pattern, e.g. '/tmp/vd_frames/frame_%04d.png'.
        output_path: path to write the MP4 to.
        duration_s: expected duration in seconds (used for the fps argument).

    Returns:
        ffmpeg stdout.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    out.parent.chmod(0o700)

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", str(FRAME_RATE),
        "-i", str(frame_pattern),
        "-t", str(duration_s),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-movflags", "+faststart",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-800:]}")
    return proc.stdout


def delete_tree(path: Path) -> None:
    try:
        import shutil
        shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass
