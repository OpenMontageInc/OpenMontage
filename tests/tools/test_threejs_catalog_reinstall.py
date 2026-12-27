"""Regression tests: catalog install must not trust a partial extract or corrupt zip.

An interrupted first extraction left source/ behind, and the old
"if not extract_root.exists(): extractall" check then skipped extraction
forever, building the manifest from the incomplete tree. Archive downloads
also wrote directly to the final path, so a failed download could leave a
truncated archive reused on the next run.
"""

import json
import zipfile
from pathlib import Path

from tools.graphics.threejs_asset_catalog import CATALOGS, ThreeJSAssetCatalog

FIXTURE_ID = "fixture-catalog"
FIXTURE_ENTRY = {
    "title": "Fixture",
    "source_url": "https://example.test/source",
    "download_url": "https://example.test/catalog.zip",
    "license": "CC0-1.0",
    "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    "tags": ["fixture"],
}


def _make_zip(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as package:
        package.writestr(
            "Models/Tree.gltf", json.dumps({"asset": {"version": "2.0"}})
        )
        package.writestr("Textures/tree.png", b"texture")


def _patch_catalog(monkeypatch, source_zip: Path, calls: list):
    monkeypatch.setitem(CATALOGS, FIXTURE_ID, FIXTURE_ENTRY)

    def fake_download(url: str, destination: Path) -> None:
        calls.append(url)
        destination.write_bytes(source_zip.read_bytes())

    monkeypatch.setattr(
        "tools.graphics.threejs_asset_catalog._download", fake_download
    )


def test_partial_extract_is_rebuilt(tmp_path, monkeypatch):
    source_zip = tmp_path / "fixture.zip"
    _make_zip(source_zip)
    calls = []
    _patch_catalog(monkeypatch, source_zip, calls)

    output = tmp_path / "installed"
    partial = output / "source" / "Models"
    partial.mkdir(parents=True)
    (partial / "Stale.gltf").write_text("{}", encoding="utf-8")

    result = ThreeJSAssetCatalog().execute({
        "operation": "install",
        "catalog_id": FIXTURE_ID,
        "output_path": str(output),
    })

    assert result.success, result.error
    assert len(calls) == 1
    assert [model["id"] for model in result.data["models"]] == ["tree"]
    assert not (output / "source" / "Models" / "Stale.gltf").exists()
    assert not (output / ".source.extract").exists()


def test_corrupt_cached_archive_is_redownloaded(tmp_path, monkeypatch):
    source_zip = tmp_path / "fixture.zip"
    _make_zip(source_zip)
    calls = []
    _patch_catalog(monkeypatch, source_zip, calls)

    output = tmp_path / "installed"
    output.mkdir()
    (output / f"{FIXTURE_ID}.zip").write_bytes(b"not a zip")

    result = ThreeJSAssetCatalog().execute({
        "operation": "install",
        "catalog_id": FIXTURE_ID,
        "output_path": str(output),
    })

    assert result.success, result.error
    assert len(calls) == 1
    assert result.data["model_count"] == 1
    assert result.data["texture_count"] == 1
    assert (output / "catalog-manifest.json").exists()
