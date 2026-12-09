"""Namen, die eine Datei benutzt, aber nirgends festlegt (fehlender Import): python3 dev/namen_pruefen.py <Ordner>

Grob, ohne pyflakes (das gibt es hier nicht). Fand am 09.12. ``DOMAIN`` in button.py (beim Umbenennen verloren).
Rückgabe 1, wenn etwas gefunden wurde.
"""
import ast, builtins, pathlib, sys

GEFUNDEN = []
for f in sorted(pathlib.Path(sys.argv[1]).glob("*.py")):
    tree = ast.parse(f.read_text())
    defined = set(dir(builtins)) | {"__file__", "__name__"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names: defined.add((a.asname or a.name).split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): defined.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)): defined.add(node.id)
        elif isinstance(node, ast.arg): defined.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name: defined.add(node.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in defined:
            print(f.name, node.lineno, node.id)
            GEFUNDEN.append(f.name)
sys.exit(1 if GEFUNDEN else 0)
