import ast
import json
from pathlib import Path


def test_wangp_static_catalog_path_resolves_inside_repository():
    repo_root = Path(__file__).resolve().parents[2]
    source = (repo_root / "backlot" / "server.py").read_text(encoding="utf-8")
    module = ast.parse(source)
    assignment = next(
        node for node in module.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "_WANGP_STATIC_CATALOG" for target in node.targets)
    )
    catalog_path = eval(compile(ast.Expression(assignment.value), str(repo_root / "backlot" / "server.py"), "eval"), {"REPO_ROOT": repo_root})
    assert catalog_path == repo_root / "public" / "data" / "wangp-static-catalog.json"
    with catalog_path.open(encoding="utf-8") as stream:
        catalog = json.load(stream)
    assert isinstance(catalog.get("models"), list)
    assert catalog["models"]


if __name__ == "__main__":
    test_wangp_static_catalog_path_resolves_inside_repository()
    print("Wan2GP catalog path and JSON regression check passed")
