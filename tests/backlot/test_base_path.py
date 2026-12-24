"""Base-path support tests for deploying Backlot behind a path prefix."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backlot import __main__ as cli
from backlot import server as server_mod
from backlot import state as state_mod

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def projects_root(tmp_path, monkeypatch):
    monkeypatch.delenv("BACKLOT_BASE_PATH", raising=False)
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setattr(state_mod, "PROJECTS_DIR", root)
    monkeypatch.setattr(server_mod, "PROJECTS_DIR", root)
    monkeypatch.setattr(server_mod, "_summary_cache", {})
    monkeypatch.setattr(server_mod, "_PROJECTS_ROOT_STR", os.path.normcase(str(root.resolve())))
    monkeypatch.setattr(server_mod, "THUMB_CACHE_DIR", tmp_path / "thumbs")
    return root


@pytest.fixture
def make_client(projects_root, monkeypatch):
    async def no_watch():
        return None

    monkeypatch.setattr(server_mod, "_watch_projects", no_watch)

    def _make(base_path=None):
        return TestClient(server_mod.create_app(base_path=base_path), base_url="http://127.0.0.1:4750")

    return _make


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _write_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (24, 16), (200, 40, 80))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    path.write_bytes(buf.getvalue())


def _make_project(root: Path, project_id: str = "film") -> Path:
    project = root / project_id
    (project / "artifacts").mkdir(parents=True)
    (project / "assets" / "images").mkdir(parents=True)
    (project / "renders").mkdir(parents=True)
    _write_json(
        project / "project.json",
        {
            "project_id": project_id,
            "title": "Film",
            "pipeline_type": "cinematic",
            "created_at": "2026-07-02T00:00:00Z",
        },
    )
    _write_json(
        project / "checkpoint_script.json",
        {
            "version": "1.0",
            "project_id": project_id,
            "pipeline_type": "cinematic",
            "stage": "script",
            "status": "awaiting_human",
            "timestamp": "2026-07-02T00:01:00Z",
            "artifacts": {},
        },
    )
    return project


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("", ""),
        ("/", ""),
        ("/openmontage", "/openmontage"),
        ("/openmontage/", "/openmontage"),
        ("openmontage", "/openmontage"),
        ("/a.b/c-d_e~f", "/a.b/c-d_e~f"),
        ("/my/p/prefix", "/my/p/prefix"),
    ],
)
def test_normalize_base_path(value, expected):
    assert server_mod.normalize_base_path(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "//evil.com",
        "//",
        "/open montage",
        "/open\tmontage",
        "/open\nmontage",
        '/open"montage',
        "/open'montage",
        "/open`montage",
        "/open\\montage",
        "/../open",
        "/./open",
        "/open/../montage",
        "/open?x=1",
        "/open#fragment",
        "/open%2Fmontage",
        "/open<montage>",
        "/open//montage",
        "https://evil.example",
        "/api",
        "/ui",
        "/media",
        "/thumb",
        "/p",
        "/API/foo",
    ],
)
def test_rejects_unsafe_base_paths(value):
    with pytest.raises(ValueError, match="base path"):
        server_mod.normalize_base_path(value)


def test_default_root_deployment_keeps_root_urls(make_client):
    with make_client() as client:
        page = client.get("/")
        assert page.status_code == 200
        assert '<meta name="backlot-base-path" content="">' in page.text
        assert "href=\"/ui/board.css?" in page.text
        assert "src=\"/ui/library.js?" in page.text
        assert "href=\"/\"" in page.text

        library_js = client.get("/ui/library.js")
        assert library_js.status_code == 200
        assert 'from "./lib.js"' in library_js.text
        assert client.get("/api/health").status_code == 200


def test_prefixed_pages_render_prefixed_assets(make_client, projects_root):
    _make_project(projects_root)

    with make_client("/openmontage/") as client:
        library = client.get("/openmontage/")
        assert library.status_code == 200
        assert '<meta name="backlot-base-path" content="/openmontage">' in library.text
        assert "href=\"/openmontage/ui/board.css?" in library.text
        assert "src=\"/openmontage/ui/library.js?" in library.text
        assert "href=\"/openmontage/\"" in library.text
        assert "sub_filter" not in library.text

        board = client.get("/openmontage/p/film")
        assert board.status_code == 200
        assert "href=\"/openmontage/ui/board.css?" in board.text
        assert "src=\"/openmontage/ui/board.js?" in board.text

        for asset in ("board.css", "board.js", "library.js", "lib.js"):
            assert client.get(f"/openmontage/ui/{asset}").status_code == 200


def test_prefixed_api_media_and_project_state(make_client, projects_root):
    project = _make_project(projects_root)
    _write_png(project / "assets" / "images" / "sc1.png")
    (project / "artifacts" / "note.txt").write_text("hello", encoding="utf-8")

    with make_client("/openmontage") as client:
        assert client.get("/openmontage/api/health").json() == {
            "ok": True, "app": "backlot", "base_path": "/openmontage"
        }
        projects = client.get("/openmontage/api/projects")
        assert projects.status_code == 200
        assert projects.json()[0]["project_id"] == "film"

        state = client.get("/openmontage/api/project/film/state")
        assert state.status_code == 200
        assert state.json()["project_id"] == "film"

        media = client.get("/openmontage/media/film/artifacts/note.txt")
        assert media.status_code == 200
        assert media.content == b"hello"

        thumb = client.get("/openmontage/thumb/film/assets/images/sc1.png?w=320")
        assert thumb.status_code == 200
        assert thumb.headers["content-type"] == "image/jpeg"

        board = client.get("/openmontage/p/film")
        assert board.status_code == 200


def test_prefixed_sse_initial_event(make_client, projects_root):
    _make_project(projects_root)
    with make_client("/openmontage") as client:
        with client.stream("GET", "/openmontage/api/project/film/events") as response:
            assert response.status_code == 200
            for line in response.iter_lines():
                if line.startswith("data:"):
                    assert '"type": "hello"' in line
                    break


def test_proxy_stripped_routes_still_work(make_client):
    """A proxy may strip the prefix before forwarding; keep root routes usable."""

    with make_client("/openmontage") as client:
        assert client.get("/api/health").status_code == 200
        root = client.get("/")
        assert root.status_code == 200
        assert "src=\"/openmontage/ui/library.js?" in root.text
        assert client.get("/ui/library.js").status_code == 200
        assert client.get("/openmontage/api/health").status_code == 200


def test_trailing_slash_redirect_keeps_prefix(make_client):
    with make_client("/openmontage") as client:
        response = client.get("/openmontage/api/health/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"].endswith("/openmontage/api/health")

        stripped = client.get("/api/health/", follow_redirects=False)
        assert stripped.status_code == 307
        assert stripped.headers["location"].endswith("/openmontage/api/health")

        root = client.get("/openmontage", follow_redirects=False)
        assert root.status_code == 307
        assert root.headers["location"].endswith("/openmontage/")


def test_base_path_can_contain_p_segment(make_client, projects_root):
    _make_project(projects_root)
    base = "/my/p/prefix"
    with make_client(base) as client:
        page = client.get(f"{base}/")
        assert page.status_code == 200
        assert f'<meta name="backlot-base-path" content="{base}">' in page.text
        board = client.get(f"{base}/p/film")
        assert board.status_code == 200

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not available for the UI helper test")
    script = (
        'globalThis.document={querySelector:()=>({content:"/my/p/prefix"})};'
        'const m=await import("./backlot/ui/lib.js");'
        'console.log(JSON.stringify([m.stripBasePath("/my/p/prefix/p/film"),'
        'm.baseURL("/p/film"),m.baseURL("/")]));'
    )
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert json.loads(result.stdout) == ["/p/film", "/my/p/prefix/p/film", "/my/p/prefix/"]


def test_html_base_path_is_attribute_escaped(projects_root, monkeypatch):
    async def no_watch():
        return None

    monkeypatch.setattr(server_mod, "_watch_projects", no_watch)
    with TestClient(server_mod.create_app(), base_url="http://127.0.0.1:4750") as client:
        page = server_mod._ui_html("index.html", ("board.css", "library.js"), '"/x&y')
        body = page.body.decode()
        assert 'content="&quot;/x&amp;y"' in body
        assert 'href="&quot;/x&amp;y/ui/board.css?' in body
        assert 'href="&quot;/x&amp;y/"' in body
        assert '"/x&y' not in body


def test_environment_variable_sets_base_path(make_client, monkeypatch):
    monkeypatch.setenv("BACKLOT_BASE_PATH", "/montage")
    with make_client(None) as client:
        page = client.get("/montage/")
        assert page.status_code == 200
        assert '<meta name="backlot-base-path" content="/montage">' in page.text
        assert client.get("/montage/api/health").status_code == 200


def test_cli_explicit_base_path_wins_over_invalid_env(monkeypatch):
    monkeypatch.setenv("BACKLOT_BASE_PATH", "//evil.example")
    assert cli._base_path("/openmontage") == "/openmontage"
    with pytest.raises(SystemExit) as excinfo:
        cli._base_path(None)
    assert "base path" in str(excinfo.value)


def test_explicit_app_base_path_ignores_invalid_env(make_client, monkeypatch):
    monkeypatch.setenv("BACKLOT_BASE_PATH", "//evil.example")
    with make_client("/openmontage") as client:
        page = client.get("/openmontage/")
        assert page.status_code == 200


def test_invalid_env_fails_clearly_when_no_explicit_path(monkeypatch):
    monkeypatch.setenv("BACKLOT_BASE_PATH", "//evil.example")
    with pytest.raises(ValueError, match="base path"):
        server_mod.create_app()


def test_import_with_invalid_env_does_not_crash():
    env = os.environ.copy()
    env["BACKLOT_BASE_PATH"] = "//evil.example"
    result = subprocess.run(
        [sys.executable, "-c", "import backlot.server"],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_foreign_host_is_rejected_under_prefix(make_client):
    with make_client("/openmontage") as client:
        response = client.get("/openmontage/api/health", headers={"Host": "attacker.example"})
        assert response.status_code == 400


def test_open_accepts_server_with_matching_base_path(monkeypatch):
    monkeypatch.setattr(cli, "_server_base_path", lambda port: "/openmontage")
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url))
    assert cli.cmd_open("film", "/openmontage") == 0
    assert opened == ["http://127.0.0.1:4750/openmontage/p/film"]


def test_open_rejects_server_with_different_base_path(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_server_base_path", lambda port: "/other")
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url))
    assert cli.cmd_open(None, "/openmontage") == 1
    assert opened == []
    out = capsys.readouterr().out
    assert "/other" in out
    assert "/openmontage" in out
    assert "--base-path" in out
