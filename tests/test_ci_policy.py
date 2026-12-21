"""The CI policy (.github/scripts/ci_policy.py, #44): what a change is, what ci-ok accepts,
and the documentation checks. Everything that decides what is required fails closed."""
import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ci_policy", ROOT / ".github" / "scripts" / "ci_policy.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)

OK = {"result": "success"}


def needs(tests="success", docs_only="false", ff="true", **over):
    """What ci-ok's needs look like; ``tests`` is the result of every job that tests the code."""
    n = {
        "changes": {"result": "success", "outputs": {"docs_only": docs_only, "fast_forward": ff}},
        "docs": OK, "release-note": OK,
        **{job: {"result": tests} for job in policy.TESTED_JOBS},
    }
    n.update(over)
    return n


# ------------------------------------------------------------------ classify
@pytest.mark.parametrize("paths, expected", [
    (["docs/vision.md"], True),
    (["docs/vision.md", "docs/sub/new.md"], True),
    ([], False),  # nothing changed: never "docs only"
    (None, False),  # git failed
    (["docs/vision.md", "README.md"], False),  # README is not in the allow-list (yet)
    (["docs/vision.md", "src/divide/app.py"], False),
    (["src/divide/manual/books/divide/Home.md"], False),  # the bundled help is shipped and tested
    (["releases/0.10.0.md"], False),
    ([".github/workflows/tests.yml"], False),
    (["docs/../src/divide/app.py"], False),
    (["documentation.md"], False),  # a prefix of "docs", not docs/
    (["Docs/vision.md"], False),
])
def test_only_docs_is_documentation_only(paths, expected):
    assert policy.docs_only(paths) is expected


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "ci@example.invalid")
    git(tmp_path, "config", "user.name", "ci")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "tool.py").write_text("x = 1\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def commit(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


def test_a_rename_out_of_docs_counts_its_new_path(repo):
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "mv", "docs/a.md", "a.md")  # docs/a.md -> a.md: the new path is outside docs/
    head = commit(repo, "rename")
    paths = policy.changed_paths(base, head, cwd=repo)
    assert sorted(paths) == ["a.md", "docs/a.md"] and not policy.docs_only(paths)


def test_a_rename_into_docs_counts_its_old_path(repo):
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "mv", "tool.py", "docs/tool.py")  # code moved under docs/: still a code change
    head = commit(repo, "rename")
    assert not policy.docs_only(policy.changed_paths(base, head, cwd=repo))


def test_a_docs_change_is_docs_only_and_a_fast_forward(repo):
    base = git(repo, "rev-parse", "HEAD")
    (repo / "docs" / "a.md").write_text("# A\n\nMore.\n", encoding="utf-8")
    head = commit(repo, "docs")
    assert policy.docs_only(policy.changed_paths(base, head, cwd=repo))
    assert policy.is_ancestor(base, head, cwd=repo) and policy.same_tree(head, head, cwd=repo)


def test_git_failing_is_not_docs_only(repo):
    assert policy.changed_paths("0" * 40, "HEAD", cwd=repo) is None
    assert not policy.docs_only(policy.changed_paths("0" * 40, "HEAD", cwd=repo))


def test_a_head_behind_its_base_is_not_a_fast_forward(repo):
    start = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-qb", "topic")
    (repo / "docs" / "a.md").write_text("# A\n\nTopic.\n", encoding="utf-8")
    head = commit(repo, "topic")
    git(repo, "checkout", "-q", "main")
    (repo / "tool.py").write_text("x = 2\n", encoding="utf-8")
    base = commit(repo, "main moved")
    assert start != base and not policy.is_ancestor(base, head, cwd=repo)


def test_classify_outside_a_pull_request_is_the_full_matrix(capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    assert policy.main(["classify", "--base", "", "--head", "", "--tested", ""]) == 0
    assert capsys.readouterr().out == "docs_only=false\nfast_forward=false\n"


# ---------------------------------------------------------------------- gate
def test_a_code_change_needs_every_job():
    assert policy.gate("pull_request", needs()) == []


def test_the_tested_jobs_are_the_matrix_and_the_acceptance_jobs():
    assert policy.TESTED_JOBS == ("tests", "package", "acceptance", "terminal", "web", "binary")


@pytest.mark.parametrize("job", ["tests", "acceptance", "terminal"])
@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", "missing"])
def test_a_code_change_without_any_tested_job_fails(job, result):
    n = needs()
    if result == "missing":
        del n[job]
    else:
        n[job] = {"result": result}
    problems = policy.gate("pull_request", n)
    assert problems and all(p.startswith(f"{job}:") for p in problems), problems
    assert policy.gate("push", n)  # main too


@pytest.mark.parametrize("job", ["tests", "acceptance", "terminal"])
def test_docs_only_may_skip_each_tested_job_but_not_fail_it(job):
    for result in ("failure", "cancelled", "missing"):
        n = needs(tests="skipped", docs_only="true")
        if result == "missing":
            del n[job]
        else:
            n[job] = {"result": result}
        assert policy.gate("pull_request", n), (job, result)


def test_docs_only_may_skip_the_matrix_and_nothing_else():
    assert policy.gate("pull_request", needs(tests="skipped", docs_only="true")) == []
    assert policy.gate("pull_request", needs(tests="failure", docs_only="true"))
    assert policy.gate("pull_request", needs(tests="cancelled", docs_only="true"))
    assert policy.gate("pull_request", needs(tests="skipped", docs_only="true", docs={"result": "failure"}))
    assert policy.gate("pull_request", needs(tests="skipped", docs_only="true", docs={"result": "skipped"}))


@pytest.mark.parametrize("value", ["", "TRUE", "yes", "1", None])
def test_anything_but_an_explicit_true_is_code(value):
    assert policy.gate("pull_request", needs(tests="skipped", docs_only=value))


def test_a_failed_or_missing_classification_fails():
    n = needs()
    n["changes"] = {"result": "failure", "outputs": {}}
    assert policy.gate("pull_request", n)
    n = needs()
    del n["changes"]
    assert policy.gate("pull_request", n)
    assert policy.gate("pull_request", {})


def test_a_pull_request_needs_its_release_note_check_and_a_fast_forward():
    assert policy.gate("pull_request", needs(**{"release-note": {"result": "skipped"}}))
    assert any("rebase" in p for p in policy.gate("pull_request", needs(ff="false")))


def test_on_push_docs_only_is_ignored_and_the_release_note_is_not_needed():
    push = needs(tests="success", **{"release-note": {"result": "skipped"}})
    assert policy.gate("push", push) == []
    assert policy.gate("push", needs(tests="skipped", docs_only="true", **{"release-note": {"result": "skipped"}}))


def test_gate_command_reads_needs_and_fails_closed(monkeypatch, capsys):
    monkeypatch.setenv("EVENT", "pull_request")
    monkeypatch.setenv("NEEDS", "not json")
    assert policy.main(["gate"]) == 1
    assert "::error title=ci-ok::" in capsys.readouterr().out


# ---------------------------------------------------------------------- docs
def test_slug_follows_github():
    assert policy.slug("4.1 Mechanisms (Run, Debug)") == "41-mechanisms-run-debug"
    assert policy.slug("The `ci-ok` gate") == "the-ci-ok-gate"
    assert policy.slug("Función simulada") == "función-simulada"


def test_doc_checks_find_what_leads_nowhere(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("# A\n\n## Same\n\n## Same\n\n```\n[not](checked.md)\n```\n", encoding="utf-8")
    (docs / "b.md").write_text(
        "# B\n\n[ok](a.md#same-1) [ok](a.md#a) [ok](#b) [web](https://example.com/x#y) `[code](no.md)`\n"
        "[bad](a.md#none) [gone](gone.md) [out](../../etc/passwd)\n\n```mermaid\nflowchart\n",
        encoding="utf-8",
    )
    (docs / "c.md").write_bytes(b"# C\n\xff\n")
    problems = policy.check_docs(tmp_path)
    assert any("b.md:4: a.md#none" in p for p in problems)
    assert any("b.md:4: gone.md: no such file" in p for p in problems)
    assert any("outside the repository" in p for p in problems)
    assert any("never closed" in p for p in problems)
    assert any("c.md: not UTF-8" in p for p in problems)
    assert len(problems) == 5, problems


def test_the_repository_docs_pass():
    assert policy.check_docs(ROOT) == []


# ------------------------------------------------- the workflow keeps the policy
# A change under .github/ is never documentation-only, so it runs the full matrix and
# these tests: weakening the gate makes them fail, unless the same diff changes them too,
# in plain sight of its review (#44).
WORKFLOW = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")


def job(name):
    m = re.search(rf"^  {re.escape(name)}:\n((?:    .*\n|\n)*)", WORKFLOW, re.M)
    assert m, f"no job {name}"
    return m.group(1)


def test_the_allow_list_is_docs_only():
    assert policy.DOCS_ONLY == ("docs/",)


def test_the_workflow_triggers_on_every_pull_request():
    on = WORKFLOW.split("\nconcurrency:")[0]
    assert re.search(r"^  pull_request:\s*$", on, re.M), "pull_request with no filter"
    assert "paths" not in on.split("pull_request:")[1], "no paths filter on pull requests"


def test_ci_ok_always_runs_and_needs_every_job():
    gate = job("ci-ok")
    assert re.search(r"^    if: always\(\)\s*$", gate, re.M)
    assert re.search(r"^    needs: \[changes, docs, tests, package, acceptance, terminal, web, binary, release-note\]\s*$", gate, re.M)
    assert "ci_policy.py gate" in gate and "toJSON(needs)" in gate
    assert "continue-on-error" not in WORKFLOW


@pytest.mark.parametrize("name", ["tests", "package", "acceptance", "terminal", "web", "binary"])
def test_only_documentation_skips_a_tested_job(name):
    tested = job(name)
    assert re.search(r"^    needs: changes\s*$", tested, re.M)
    assert re.search(r"^    if: needs\.changes\.outputs\.docs_only != 'true'\s*$", tested, re.M)


def test_the_acceptance_jobs_run_on_linux_each_its_own_folder_and_nothing_twice():
    """acceptance/ is outside the tests job's testpaths, and each acceptance job names one folder."""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^testpaths = \["tests"\]\s*$', pyproject, re.M)
    assert re.search(r"python -m pytest [^\n]*-o faulthandler_timeout=60\s*$", job("tests"), re.M)  # no folder named
    for name, folder in (("acceptance", "acceptance/journeys"), ("terminal", "acceptance/terminal")):
        body = job(name)
        assert re.search(r"^    runs-on: ubuntu-latest\s*$", body, re.M) and "matrix" not in body
        runs = re.findall(r"python -m pytest .*$", body, re.M)
        assert len(runs) == 1 and runs[0].rstrip().endswith(folder), runs
        assert 'DIVIDE_ACCEPTANCE_STRICT: "1"' in body  # a scenario that cannot run fails, never skips


def test_a_hanging_test_is_named_shown_and_stopped():
    """#30: a test that hangs fails with its tracebacks (pytest-timeout, tests/conftest.py) instead of silencing the
    job until timeout-minutes; faulthandler dumps the threads before that; the slowest tests are listed; the screens
    of the waits that ran out are kept when the job fails (#47)."""
    tests = job("tests")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    conftest = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert '"pytest-timeout>=' in pyproject.split("dev = [")[1].split("]")[0]
    timeout = int(re.search(r"^TEST_TIMEOUT = (\d+)", conftest, re.M).group(1))
    dump = int(re.search(r"-o faulthandler_timeout=(\d+)", tests).group(1))
    assert 0 < dump < timeout < int(re.search(r"^    timeout-minutes: (\d+)", tests, re.M).group(1)) * 60
    assert "--durations=" in tests and "DIVIDE_TEST_EVIDENCE:" in tests
    upload = tests.split("Evidence of the waits that ran out")[1]
    assert "if: failure()" in upload and "upload-artifact" in upload and "test-evidence" in upload


def test_only_documentation_skips_the_matrix():
    tests = job("tests")
    assert "ci_policy.py classify" in job("changes") and "ci_policy.py docs" in job("docs")
    assert not re.search(r"^    if:", job("docs"), re.M) and not re.search(r"^    if:", job("changes"), re.M)


# ------------------------------- supported platforms: Linux and Windows; macOS experimental
# The required matrix is the supported platforms; macOS runs the same suite in its own
# workflow, which nothing requires and which cannot hold back a release.
MACOS = (ROOT / ".github" / "workflows" / "macos.yml").read_text(encoding="utf-8")
RELEASE = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")


def test_the_required_matrix_is_linux_and_windows_each_with_3_11_and_3_12():
    tests = job("tests")
    assert re.search(r"^        os: \[ubuntu-latest, windows-latest\]\s*$", tests, re.M)
    assert re.search(r'^        python: \["3\.11", "3\.12"\]\s*$', tests, re.M)
    assert "include:" not in tests and "exclude:" not in tests  # every pair, none added or left out
    assert "macos-latest" not in tests
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.11"' in pyproject  # the oldest tested is the oldest supported
    for version in ("3.11", "3.12"):
        assert f'"Programming Language :: Python :: {version}"' in pyproject


def test_the_command_line_runs_in_every_cell_of_the_matrix():
    assert re.search(r"^          divide --version\n          divide --help\s*$", job("tests"), re.M)


def test_the_wheel_is_built_installed_alone_and_checked():
    """The package job: sdist and wheel built, the wheel installed in a clean environment and run from outside
    the checkout, then .github/scripts/check_wheel.py (package data and metadata)."""
    body = job("package")
    assert "python -m build" in body and "python -m venv /tmp/clean" in body and "pip install dist/*.whl" in body
    assert re.search(r"^          cd /tmp\s*$", body, re.M)
    assert "/tmp/clean/bin/divide --version" in body and "/tmp/clean/bin/python" in body and "check_wheel.py" in body


def test_the_release_builds_the_wheel_and_a_packaging_change_builds_without_publishing():
    on = RELEASE.split("\non:\n")[1].split("\nconcurrency:")[0]
    paths = on.split("pull_request:")[1]
    assert '"packaging/**"' in paths and '".github/workflows/release.yml"' in paths
    assert "github.event_name == 'pull_request' && github.ref" in RELEASE.split("concurrency:")[1].split("permissions:")[0]
    plan = RELEASE.split("\n  plan:\n")[1].split("\n  build:\n")[0]
    # a pull request builds; only the branch that finds a new version with its note sets publish=true
    assert plan.count("publish=true") == 1
    assert '[ "$GITHUB_EVENT_NAME" = pull_request ]; then\n            echo "Built by hand or for a pull request' in plan
    assert re.search(r"^    needs: \[plan, build, python\]\n    if: needs\.plan\.outputs\.publish == 'true'", RELEASE, re.M)
    python = RELEASE.split("\n  python:\n")[1].split("\n  release:\n")[0]
    assert "python -m build --outdir out" in python and "check_wheel.py" in python and "name: python" in python


def test_macos_runs_only_by_hand():
    on = MACOS.split("\non:\n")[1].split("\nconcurrency:")[0]
    assert on.strip() == "workflow_dispatch:", "no automatic macOS runs: no push, pull_request or schedule"


def test_macos_runs_the_whole_suite_in_a_workflow_nothing_requires():
    assert re.search(r"^name: macOS \(experimental\)\s*$", MACOS, re.M)
    assert re.search(r"^    runs-on: macos-latest\s*$", MACOS, re.M)
    runs = re.findall(r"python -m pytest .*$", MACOS, re.M)
    assert len(runs) == 1 and "-v -p no:cacheprovider -rs -o faulthandler_timeout=300" in runs[0]
    assert not re.search(r"pytest [^\n]*(acceptance|tests/)", MACOS), "the whole suite (testpaths), no folder"
    assert "if: always()" in MACOS and "upload-artifact" in MACOS  # its report, passed or failed
    assert "ci-ok" not in MACOS and "ci_policy.py" not in MACOS  # not the gate, nor a job of it


def test_a_macos_failure_is_shown_as_one():
    for text in (MACOS, WORKFLOW):
        assert "continue-on-error" not in text
        assert not re.search(r"(?i)\b(rerun|retry|retries|reruns|flaky)\b[^\n]*:", text), "no automatic retries"
    assert "pytest-rerunfailures" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_a_release_follows_the_tests_workflow_only_and_builds_no_macos():
    assert re.search(r"^    workflows: \[tests\]\s*$", RELEASE, re.M), "macOS (experimental) never holds a release"
    targets = re.findall(r"target: ([a-z0-9_-]+)", RELEASE)
    assert sorted(targets) == ["linux-arm64", "linux-x86_64", "windows-x86_64"]
    assert "macos" not in RELEASE.split("include:")[1].split("timeout-minutes")[0]
    assert not re.search(r"^  homebrew:", RELEASE, re.M), "no formula to the tap while macOS is experimental"
    assert "--homebrew" not in RELEASE


# ------------------------------------- what may not pass as documentation (#48 review)
def test_a_plain_docs_edit_reports_its_modes(repo):
    base = git(repo, "rev-parse", "HEAD")
    (repo / "docs" / "a.md").write_text("# A\n\nEdited.\n", encoding="utf-8")
    head = commit(repo, "edit")
    assert policy.changes(base, head, cwd=repo) == [("docs/a.md", "100644", "100644")]
    assert policy.docs_only(policy.changes(base, head, cwd=repo))


def test_a_symlink_under_docs_is_code(repo):
    base = git(repo, "rev-parse", "HEAD")
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo, input="../tool.py",
                          capture_output=True, text=True, check=True).stdout.strip()
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},docs/link.md")  # no symlink on disk needed
    git(repo, "commit", "-qm", "symlink")
    found = policy.changes(base, "HEAD", cwd=repo)
    assert found == [("docs/link.md", "000000", "120000")] and not policy.docs_only(found)


def test_a_submodule_under_docs_is_code(repo):
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},docs/sub")
    git(repo, "commit", "-qm", "gitlink")
    found = policy.changes(base, "HEAD", cwd=repo)
    assert found == [("docs/sub", "000000", "160000")] and not policy.docs_only(found)


def test_an_executable_under_docs_is_code(repo):
    base = git(repo, "rev-parse", "HEAD")
    (repo / "docs" / "run.md").write_text("# Run\n", encoding="utf-8")
    git(repo, "add", "--chmod=+x", "docs/run.md")
    git(repo, "commit", "-qm", "exec")
    found = policy.changes(base, "HEAD", cwd=repo)
    assert found == [("docs/run.md", "000000", "100755")] and not policy.docs_only(found)


def test_a_deleted_doc_is_documentation(repo):
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "rm", "-q", "docs/a.md")
    head = commit(repo, "delete")
    assert policy.changes(base, head, cwd=repo) == [("docs/a.md", "100644", "000000")]
    assert policy.docs_only(policy.changes(base, head, cwd=repo))


@pytest.mark.parametrize("entry", [("docs/a.md", "100644", "120000"), ("docs/a.md", "120000", "100644"),
                                   ("docs/a.md", "100644", "100755"), ("docs/a.md", "100644", "160000"),
                                   ("docs/a.md", "100644", "040000")])
def test_any_mode_but_a_plain_file_is_code(entry):
    assert not policy.docs_only([entry])


def test_a_sibling_folder_with_the_same_prefix_is_outside(tmp_path):
    # /x/repo and /x/repo-evil: a string prefix would take the second for the first
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (tmp_path / "repo-evil").mkdir()
    (tmp_path / "repo-evil" / "a.md").write_text("# A\n", encoding="utf-8")
    (root / "docs" / "b.md").write_text("# B\n\n[x](../../repo-evil/a.md)\n", encoding="utf-8")
    assert policy.check_docs(root) == ["docs/b.md:3: ../../repo-evil/a.md: outside the repository"]


def _symlink(link, target, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("no symbolic links here")


def test_symlinks_in_docs_are_reported_and_not_followed(tmp_path):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text("# S\n\n[gone](nowhere.md)\n", encoding="utf-8")
    _symlink(root / "docs" / "file.md", outside / "secret.md")
    _symlink(root / "docs" / "folder", outside, is_dir=True)
    problems = policy.check_docs(root)
    assert sorted(problems) == ["docs/file.md: a symbolic link (documentation holds ordinary files only)",
                                "docs/folder: a symbolic link (documentation holds ordinary files only)"], problems


def test_a_link_through_a_symlink_out_of_the_repository_is_outside(tmp_path):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (tmp_path / "outside.md").write_text("# O\n", encoding="utf-8")
    _symlink(root / "inside.md", tmp_path / "outside.md")  # outside docs/, pointing out of the repository
    (root / "docs" / "b.md").write_text("# B\n\n[x](../inside.md)\n", encoding="utf-8")
    assert policy.check_docs(root) == ["docs/b.md:3: ../inside.md: outside the repository"]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes here")
def test_a_named_pipe_in_docs_is_reported_not_read(tmp_path):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    os.mkfifo(root / "docs" / "pipe.md")  # reading it would block
    assert policy.check_docs(root) == ["docs/pipe.md: not an ordinary file"]


# ----------------------------------------- the wheel's contents (.github/scripts/check_wheel.py)
wspec = importlib.util.spec_from_file_location("check_wheel", ROOT / ".github" / "scripts" / "check_wheel.py")
check_wheel = importlib.util.module_from_spec(wspec)
wspec.loader.exec_module(check_wheel)


def test_the_wheel_must_hold_the_php_helpers_the_help_and_the_catalogues():
    files = check_wheel.expected(ROOT)
    assert any(f.startswith("run/") and f.endswith(".php") for f in files)
    assert {"manual/books.json", "manual/search.sqlite", "locale/es/LC_MESSAGES/divide.mo"} <= files
    assert any(f.startswith("manual/books/divide/") for f in files) and any(f.startswith("manual/books/divide.es/") for f in files)


def wheel_meta(**over):
    from email.message import Message
    m = Message()
    values = {"License-Expression": "GPL-3.0-or-later", "Requires-Python": ">=3.11",
              "Description-Content-Type": "text/markdown", "Description": "# divide\n\nAn IDE",
              "Project-URL": "Repository, https://github.com/divengine/divide", **over}
    for key, value in values.items():
        if value is not None:
            m[key] = value
    return m


def installed_copy(tmp_path, leave_out=()):
    target = tmp_path / "site-packages" / "divide"
    for name in check_wheel.expected(ROOT) - set(leave_out):
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(b"")
    return target


def test_a_complete_wheel_passes(tmp_path):
    assert check_wheel.problems(ROOT, installed_copy(tmp_path), wheel_meta()) == []


def test_a_missing_file_a_wrong_license_and_the_checkout_are_reported(tmp_path):
    found = check_wheel.problems(ROOT, installed_copy(tmp_path, ["manual/books.json"]),
                                 wheel_meta(**{"License-Expression": "MIT", "Project-URL": None}))
    assert "missing from the wheel: manual/books.json" in found
    assert any("License-Expression" in f for f in found) and "metadata: no Repository link" in found
    assert any("from the checkout" in f for f in check_wheel.problems(ROOT, ROOT / "src" / "divide", wheel_meta()))
