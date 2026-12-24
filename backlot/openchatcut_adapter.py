"""Strict adapter from a basic OpenChatCut project export to Montage edit_decisions."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any


class OpenChatCutImportError(ValueError):
    pass


def _media_index(asset_manifest: dict[str, Any]) -> tuple[dict[str, dict], dict[str, list[dict]]]:
    assets = asset_manifest.get("assets")
    if not isinstance(assets, list):
        raise OpenChatCutImportError("Project Montage chưa có asset_manifest để nối media")
    by_id: dict[str, dict] = {}
    by_name: dict[str, list[dict]] = {}
    for asset in assets:
        if not isinstance(asset, dict) or not isinstance(asset.get("id"), str) or not isinstance(asset.get("path"), str):
            continue
        by_id[asset["id"]] = asset
        by_name.setdefault(PurePosixPath(asset["path"].replace("\\", "/")).name.casefold(), []).append(asset)
    return by_id, by_name


def _resolve_asset(item: dict, project_assets: dict[str, dict], by_id: dict[str, dict], by_name: dict[str, list[dict]]) -> dict:
    source_id = item.get("sourceAssetId")
    if isinstance(source_id, str) and source_id in by_id:
        return by_id[source_id]
    source = project_assets.get(source_id) if isinstance(source_id, str) else None
    filename = (source or {}).get("sourceFilename") or item.get("sourceFilename") or (source or {}).get("name") or item.get("name")
    if isinstance(filename, str) and filename.strip():
        matches = by_name.get(PurePosixPath(filename.replace("\\", "/")).name.casefold(), [])
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise OpenChatCutImportError(f"Tên media '{filename}' khớp nhiều asset Montage; cần nối bằng asset ID")
    raise OpenChatCutImportError(f"Không tìm thấy media Montage tương ứng cho clip '{item.get('name') or item.get('id')}'")


def convert_project(
    project: dict[str, Any],
    asset_manifest: dict[str, Any],
    current_edit: dict[str, Any],
) -> dict[str, Any]:
    """Convert only a contiguous, single-video-track rough cut; reject lossy cases."""
    if isinstance(project.get("doc"), dict):
        project = project["doc"]
    if not isinstance(project.get("timelines"), list) or not isinstance(project.get("assets"), list):
        raise OpenChatCutImportError("Tệp không phải OpenChatCut ProjectDoc có timelines và assets")
    timelines = project["timelines"]
    timeline = next((item for item in timelines if isinstance(item, dict) and item.get("id") == project.get("activeTimelineId")), None)
    if timeline is None and timelines:
        timeline = timelines[0] if isinstance(timelines[0], dict) else None
    if not timeline:
        raise OpenChatCutImportError("OpenChatCut project không có timeline đang chọn")
    try:
        fps = float(timeline.get("fps"))
    except (TypeError, ValueError):
        fps = 0
    if fps <= 0:
        raise OpenChatCutImportError("Frame rate của timeline không hợp lệ")
    items = timeline.get("items")
    if not isinstance(items, list) or not items:
        raise OpenChatCutImportError("Timeline OpenChatCut đang trống")
    if timeline.get("transitions"):
        raise OpenChatCutImportError("Bản chuyển hiện chưa nhận timeline có transition; hãy bỏ transition trước khi nhập")
    tracks = timeline.get("tracks") if isinstance(timeline.get("tracks"), dict) else {}
    visual = []
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", ""))
        track_id = str(item.get("track", ""))
        track_meta = tracks.get(track_id) if isinstance(tracks.get(track_id), dict) else {}
        track_kind = str(track_meta.get("kind") or ("video" if track_id.upper().startswith("V") else "audio" if track_id.upper().startswith("A") else "caption"))
        if kind in {"video", "image", "gif", "svg"}:
            if track_kind != "video" or track_id.upper() != "V1":
                raise OpenChatCutImportError("Bản nhập hiện yêu cầu các clip hình nằm trên một track video V1")
            visual.append(item)
        else:
            raise OpenChatCutImportError(f"Bản nhập hiện chưa ánh xạ track/clip loại '{kind}'; chưa lưu để tránh mất chỉnh sửa")

    try:
        visual.sort(key=lambda item: (int(item.get("startFrame", -1)), str(item.get("id", ""))))
    except (TypeError, ValueError):
        raise OpenChatCutImportError("Vị trí frame của clip không hợp lệ")
    project_assets = {asset.get("id"): asset for asset in project["assets"] if isinstance(asset, dict) and isinstance(asset.get("id"), str)}
    by_id, by_name = _media_index(asset_manifest)
    cuts = []
    cursor = 0
    for index, item in enumerate(visual, start=1):
        try:
            start = int(item["startFrame"])
            duration = int(item["durationInFrames"])
            source_in = int(item.get("srcInFrame", 0))
            speed = float(item.get("playbackRate", 1) or 1)
        except (KeyError, TypeError, ValueError):
            raise OpenChatCutImportError("Clip có time/frame không hợp lệ")
        if start != cursor or duration <= 0 or source_in < 0 or speed <= 0:
            raise OpenChatCutImportError("Bản nhập hiện yêu cầu một timeline liền mạch không overlap hoặc gap")
        asset = _resolve_asset(item, project_assets, by_id, by_name)
        source_out = (source_in + duration * speed) / fps
        asset_duration = asset.get("duration_seconds")
        if isinstance(asset_duration, (int, float)) and asset_duration > 0 and source_out > asset_duration + (1 / fps):
            raise OpenChatCutImportError(f"Clip '{item.get('name') or item.get('id')}' vượt quá thời lượng asset nguồn")
        cuts.append({
            "id": str(item.get("id") or f"openchatcut-{index}"),
            "source": asset["path"],
            "in_seconds": round(source_in / fps, 6),
            "out_seconds": round(source_out, 6),
            "speed": speed,
            "layer": "primary",
            "reason": "Imported from OpenChatCut timeline",
        })
        cursor = start + duration

    if not cuts:
        raise OpenChatCutImportError("Không tìm thấy clip hình có thể nhập")
    result = dict(current_edit)
    result["version"] = "1.0"
    result["cuts"] = cuts
    metadata = dict(result.get("metadata") or {})
    metadata["editor_source"] = "OpenChatCut"
    metadata["openchatcut_timeline_id"] = str(timeline.get("id", ""))
    metadata["openchatcut_fps"] = fps
    result["metadata"] = metadata
    return result
