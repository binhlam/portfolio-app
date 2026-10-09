import ast
import sys
from pathlib import Path


def test_inner_layers_import_only_standard_library_and_inner_layers():
    root = Path(__file__).parents[2] / "app"
    violations = []
    for layer in ("domain", "application"):
        for path in (root / layer).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module or ""]
                for module in modules:
                    allowed = module.split(".")[0] in sys.stdlib_module_names
                    allowed |= module.startswith("app.domain")
                    allowed |= layer == "application" and module.startswith("app.application")
                    if not allowed:
                        violations.append(f"{path.relative_to(root)} imports {module}")
    assert violations == []

