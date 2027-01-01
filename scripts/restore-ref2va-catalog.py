"""Restore inherited fields omitted by the static fine-tune exporter."""
import json
from pathlib import Path

catalog = Path(__file__).resolve().parents[1] / "public/data/wangp-static-catalog.json"
data = json.loads(catalog.read_text())
models = {row["model_type"]: row for row in data["models"]}
for variant, base in [
    ("minimax_h3_singularity_v2", "minimax_h3_ref2va"),
    ("minimax_h3_ref2va_hyperflow", "minimax_h3_ref2va_pruned"),
]:
    child, parent = models[variant], models[base]
    assert child["base_type"] == base
    if not child.get("resolution_choices") and not child.get("media_inputs"):
        for key in ("inputs", "media_inputs", "capabilities", "setting_values", "resolution_choices", "resolution_selected"):
            child[key] = parent[key]
        for key in ("inputs", "media_inputs", "capabilities", "setting_values"):
            child["metadata"][key] = child[key]
        child["defaults"] = {**parent["defaults"], **child["defaults"]}
        child["definition"] = {**parent["definition"], **child["definition"]}
        for key in ("fps", "frames_steps", "frames_minimum"):
            child["definition"][key] = parent["definition"][key]
    assert child["defaults"]["model_type"] == variant
    assert all(child["metadata"]["media_inputs"][kind]["reference"] for kind in ("image", "audio", "video"))
    assert any(item["value"] == "576x320" for item in child["resolution_choices"])
    assert child["definition"]["fps"] == 24
    assert child["definition"]["frames_steps"] == 17
    assert {"image_refs", "video_guide", "audio_guide"} <= child["defaults"].keys()
    print(variant, child["defaults"]["num_inference_steps"])
if __name__ == "__main__":
    original = catalog.read_text()
    import sys
    if "--check" in sys.argv:
        if json.loads(original) != data:
            raise SystemExit("Run scripts/restore-ref2va-catalog.py to restore inherited input definitions")
    elif json.loads(original) != data:
        catalog.write_text(json.dumps(data, ensure_ascii=False) + ("\n" if original.endswith("\n") else ""))
