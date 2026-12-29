from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.video.video_compose import VideoCompose

SRT = "1\n00:00:00,000 --> 00:00:01,000\nhello\n"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class SubtitleBurnQuotedPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
            "testsrc2=size=32x32:rate=20:duration=2", "-f", "lavfi", "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-c:v", "libx264", "-c:a", "aac", "-shortest", str(self.source),
        ], check=True, capture_output=True)

    def subtitles_in(self, directory):
        folder = self.root / directory
        folder.mkdir()
        path = folder / "captions.srt"
        path.write_text(SRT, encoding="utf-8")
        return path

    def assert_output(self, result, path):
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.data["output"], str(path))
        info = json.loads(subprocess.run([
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
            "-of", "json", str(path),
        ], check=True, capture_output=True, text=True).stdout)
        self.assertIn("video", {s["codec_type"] for s in info["streams"]})

    def burn(self, directory):
        subtitles = self.subtitles_in(directory)
        output = self.root / "subtitled.mp4"
        result = VideoCompose().execute({
            "operation": "burn_subtitles",
            "input_path": str(self.source),
            "subtitle_path": str(subtitles),
            "output_path": str(output),
        })
        self.assert_output(result, output)

    def test_burn_subtitles_from_apostrophe_directory(self):
        self.burn("Rudy's captions")

    def test_burn_subtitles_plain_path_still_works(self):
        self.burn("plain captions")

    def test_compose_with_subtitles_from_apostrophe_directory(self):
        subtitles = self.subtitles_in("Rudy's captions")
        # Output stays outside that directory, so only the subtitles path is quoted.
        output = self.root / "composed.mp4"
        result = VideoCompose().execute({
            "operation": "compose",
            "output_path": str(output),
            "subtitle_path": str(subtitles),
            "edit_decisions": {
                "metadata": {"compose_target": {"width": 32, "height": 32}},
                "cuts": [
                    {"source": str(self.source), "in_seconds": 0, "out_seconds": 1},
                ],
            },
        })
        self.assert_output(result, output)


if __name__ == "__main__":
    unittest.main()
