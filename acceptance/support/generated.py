"""An independent check of what examples/generator produced.

It never uses the generator's own code (lib/generator.php, functions/quality/verify.php): it reads
the model with Python, checks the class with ``php -l`` and loads it in a PHP process of its own
to read it back through Reflection, recomputes the hashes, and reads the README and the report.
Each problem is a sentence; an empty list means the artifacts say what the model says.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

# Loads one class file and prints what it declares, as JSON. Nothing of the generator is loaded.
INSPECT = r"""
$file = $argv[1]; $class = $argv[2];
require $file;
if (!class_exists($class, false)) { echo json_encode(['error' => "no class $class"]); exit(0); }
$r = new ReflectionClass($class);
$params = [];
foreach ($r->getConstructor()?->getParameters() ?? [] as $p) {
    $t = $p->getType();
    $params[] = ['name' => $p->getName(), 'type' => $t instanceof ReflectionNamedType ? $t->getName() : (string) $t,
                 'nullable' => $t?->allowsNull() ?? true, 'promoted' => $p->isPromoted(),
                 'readonly' => $p->isPromoted() && $r->getProperty($p->getName())->isReadOnly()];
}
echo json_encode(['final' => $r->isFinal(), 'params' => $params,
                  'methods' => array_map(fn ($m) => $m->getName(), $r->getMethods(ReflectionMethod::IS_PUBLIC))]);
"""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(project: Path, output: str = "build", model_file: str = "model/package_info.json") -> list[str]:
    problems: list[str] = []
    model = json.loads((project / model_file).read_text(encoding="utf-8"))
    out = project / output
    php_file = out / "src" / f"{model['class']}.php"
    readme = out / "README.md"
    for path in (php_file, readme, out / "manifest.json", out / "report.json"):
        if not path.is_file():
            problems.append(f"{path.relative_to(project).as_posix()} was not generated")
    if problems:
        return problems

    php = shutil.which("php") or "php"
    lint = subprocess.run([php, "-l", str(php_file)], capture_output=True, text=True, timeout=60)
    if lint.returncode != 0:
        problems.append(f"php -l: {lint.stdout.strip() or lint.stderr.strip()}")
        return problems

    fqcn = model["namespace"] + "\\" + model["class"]
    got = subprocess.run([php, "-r", INSPECT, str(php_file), fqcn], capture_output=True, text=True, timeout=60)
    try:
        cls = json.loads(got.stdout)
    except ValueError:
        return problems + [f"the class could not be inspected: {got.stdout.strip()} {got.stderr.strip()}"]
    if "error" in cls:
        return problems + [cls["error"]]
    expected = [(f["name"], f["type"], bool(f.get("nullable", False))) for f in model["fields"]]
    actual = [(p["name"], p["type"], p["nullable"]) for p in cls["params"]]
    if actual != expected:
        problems.append(f"constructor parameters {actual} are not the model's fields {expected}")
    if not all(p["promoted"] and p["readonly"] for p in cls["params"]):
        problems.append("not every constructor parameter is a promoted readonly property")
    for method in ("fromArray", "toArray"):
        if method not in cls["methods"]:
            problems.append(f"no public {method}()")

    text = readme.read_text(encoding="utf-8")
    for field in model["fields"]:
        if f"`{field['name']}`" not in text:
            problems.append(f"README.md does not list {field['name']}")

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    listed = manifest.get("outputs", {})
    for relative in (f"src/{model['class']}.php", "README.md"):
        if listed.get(relative) != sha256(out / relative):
            problems.append(f"manifest.json's hash of {relative} is not the file's")
    return problems


def report(project: Path, output: str = "build") -> dict:
    return json.loads((project / output / "report.json").read_text(encoding="utf-8"))
