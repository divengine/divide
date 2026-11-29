"""The acceptance tests' own checks, checked: each must fail when what it guards is broken.

- The process check finds a process of the test that outlives it, and only that test's.
- The independent check of examples/generator's artifacts reports each kind of defect.
"""
import os
import subprocess
import sys
from pathlib import Path

import psutil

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


LEAKING_SCENARIO = '''
import subprocess, sys

def test_passes_but_leaves_a_process(box, evidence, no_process_left):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)  # leaked"],
                             env=box.env(), start_new_session=True)
    (evidence / "pid").write_text(str(child.pid))
    assert True  # the body passes: only the teardown finds the process
'''


def test_a_process_left_by_a_passing_scenario_fails_it_and_its_evidence_is_kept(tmp_path):
    """The failure is found in a fixture's teardown, after the body passed: the evidence (with the
    process's details) must still reach DIVIDE_ACCEPTANCE_ARTIFACTS, as CI uploads it."""
    acceptance = Path(__file__).resolve().parents[1]
    suite = tmp_path / "suite"
    suite.mkdir()
    (suite / "conftest.py").write_text(
        "import importlib.util, sys\n"
        f"sys.path.insert(0, {str(acceptance)!r})\n"
        f"spec = importlib.util.spec_from_file_location('acceptance_conftest', {str(acceptance / 'conftest.py')!r})\n"
        "module = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(module)\n"
        "globals().update({k: v for k, v in vars(module).items() if not k.startswith('__')})\n",
        encoding="utf-8")
    (suite / "test_leak.py").write_text(LEAKING_SCENARIO, encoding="utf-8")
    artifacts = tmp_path / "artifacts"
    env = dict(os.environ, DIVIDE_ACCEPTANCE_ARTIFACTS=str(artifacts))
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(suite),
                          "-c", os.devnull, str(suite / "test_leak.py")],
                         capture_output=True, text=True, timeout=120, env=env, cwd=suite)
    assert run.returncode != 0, run.stdout
    assert "1 passed, 1 error" in run.stdout, run.stdout[-2000:]
    assert "processes left behind after the scenario" in run.stdout
    kept = list(artifacts.glob("*/processes.txt"))
    assert len(kept) == 1, list(artifacts.rglob("*"))
    text = kept[0].read_text(encoding="utf-8")
    pid = int((kept[0].parent / "pid").read_text())
    assert f"pid={pid}" in text and "leaked" in text and "cmdline=" in text
    assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE  # killed
