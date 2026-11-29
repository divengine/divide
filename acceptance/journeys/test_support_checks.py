"""The acceptance tests' own checks, checked: each must fail when what it guards is broken.

- The process check finds a process of the test that outlives it, and only that test's.
- The independent check of examples/generator's artifacts reports each kind of defect.
"""
import subprocess
import sys

import pytest

from support import generated, processes
from support.isolation import sandbox


def test_the_process_check_finds_a_survivor_and_only_this_tests(tmp_path):
    box, other = sandbox(tmp_path / "a"), sandbox(tmp_path / "b")
    survivor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env=box.env(),
                                start_new_session=True)
    try:
        assert [p.pid for p in processes.wait_none_left(box.run_id, timeout=2)] == [survivor.pid]
        assert processes.wait_none_left(other.run_id, timeout=0.2) == []
    finally:
        survivor.kill()
        survivor.wait()
    assert processes.wait_none_left(box.run_id, timeout=5) == []


@pytest.fixture
def generated_once(generator_project):
    root = generator_project
    run = subprocess.run(["php", "vendor/divengine/runner/bin/run.php", "flows/generate_php_dto.yml",
                          "--context", "generate.json", "--root", "functions"], cwd=root, capture_output=True,
                         text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    assert generated.check(root) == []
    return root


@pytest.mark.parametrize("old, new, expected", [
    ("public readonly ?string $homepage", "public readonly string $homepage", "are not the model's fields"),
    ("public readonly int $downloads", "public int $downloads", "promoted readonly"),
    ("function toArray", "function asArray", "no public toArray()"),
    ("final class", "final clas", "php -l"),
])
def test_the_artifact_check_reports_a_broken_class(generated_once, old, new, expected):
    php = generated_once / "build" / "src" / "PackageInfo.php"
    text = php.read_text(encoding="utf-8")
    assert old in text
    php.write_text(text.replace(old, new), encoding="utf-8")
    assert any(expected in problem for problem in generated.check(generated_once))


def test_the_artifact_check_reports_a_readme_or_manifest_that_disagrees(generated_once):
    readme = generated_once / "build" / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace("`score`", "`scor`"), encoding="utf-8")
    problems = generated.check(generated_once)
    assert "README.md does not list score" in problems
    assert "manifest.json's hash of README.md is not the file's" in problems
