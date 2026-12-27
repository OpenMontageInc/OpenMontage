"""TerminalScene shows the spaces of its lines, as a terminal does."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_terminal_lines_keep_their_spaces() -> None:
    """HTML joins spaces, which put the columns of "ls -l" or a file tree out of line."""
    source = (REPO_ROOT / "remotion-composer/src/components/TerminalScene.tsx").read_text(encoding="utf-8")
    body = source[source.index("{/* Terminal body */}") :]
    style = body[: body.index("lineHeight")]
    assert 'whiteSpace: "pre-wrap"' in style
