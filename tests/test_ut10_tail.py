"""UT-10 tail: committing a `git mv`, and the deprecated files in the PR text."""
import json
import os
import re
import subprocess
from types import SimpleNamespace

import pytest

from infrastructure import local_ports as ports
from infrastructure import run_dirs
from infrastructure.local_ports import LocalPorts

MAX_PATH_SHOWN, MAX_REASON_SHOWN, MAX_ENTRIES = 300, 500, 50
RUN_ID = "run-1"
ITEM = re.compile(r"- `([^`]*)`: `([^`]*)`")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key, value in (("NAME", "t"), ("EMAIL", "t@localhost")):
        for who in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{who}_{key}", value)
    project = tmp_path / "project"
    project.mkdir()
    git(project, "init", "-q", "-b", "main")
    for name in ("old.py", "other.py"):
        (project / name).write_text(f"{name}\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "base")
    return project


def committed(project):
    return git(project, "show", "--no-renames", "--name-status", "--format=", "HEAD").splitlines()


# A. committing the paths of a rename

def test_commit_of_a_git_mv_holds_the_deletion_and_the_addition(repo):
    git(repo, "mv", "old.py", "new.py")
    LocalPorts().commit(str(repo), "rename", ["old.py", "new.py"])
    assert sorted(committed(repo)) == ["A\tnew.py", "D\told.py"]
    assert git(repo, "log", "-1", "--format=%s").strip() == "rename"


def test_commit_of_a_removed_file_and_a_new_one_holds_both(repo):
    (repo / "old.py").unlink()
    (repo / "new.py").write_text("new\n")
    LocalPorts().commit(str(repo), "rename", ["old.py", "new.py"])
    assert git(repo, "ls-files").split() == ["new.py", "other.py"]
    assert git(repo, "status", "--porcelain") == ""


def test_commit_of_a_rename_leaves_an_unrelated_dirty_file(repo):
    git(repo, "mv", "old.py", "new.py")
    (repo / "other.py").write_text("dirty\n")
    LocalPorts().commit(str(repo), "rename", ["old.py", "new.py"])
    assert git(repo, "status", "--porcelain").strip() == "M other.py"
    assert "other.py" not in "".join(committed(repo))


def test_a_path_that_exists_nowhere_does_not_break_the_commit_of_the_others(repo):
    (repo / "other.py").write_text("changed\n")
    LocalPorts().commit(str(repo), "edit", ["never-existed.py", "other.py"])
    assert committed(repo) == ["M\tother.py"]


@pytest.mark.parametrize("path", ["../escape.py", "/etc/hosts"])
def test_an_escaping_path_is_still_refused(repo, path):
    (repo / "other.py").write_text("changed\n")
    with pytest.raises(Exception):  # noqa: B017 - as today: git or the guard refuses it
        LocalPorts().commit(str(repo), "edit", ["other.py", path])
    assert git(repo, "log", "-1", "--format=%s").strip() == "base"


# B and C. the PR text

@pytest.fixture
def pr(tmp_path, monkeypatch):
    """open_pr without git push and gh: returns the body the PR was created with."""
    runs = tmp_path / "runs"
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs))
    monkeypatch.setenv("FACTORY_RUN_ID", RUN_ID)
    created = []

    def run(cmd, cwd=None, check=True, timeout=None):
        if cmd[0] == "gh" and cmd[2] == "create":
            created.append(cmd)
            return SimpleNamespace(returncode=0, stdout="https://github.com/x/y/pull/7\n")
        return SimpleNamespace(returncode=1, stdout="")
    monkeypatch.setattr(ports, "run", run)

    def open_pr(task=None):
        task = {"id": "001", "path": "tasks/001-a.md", **(task or {})}
        LocalPorts().open_pr("/p", "factory/x-001", task)
        return created[-1][created[-1].index("--body") + 1]
    open_pr.runs = runs
    return open_pr


def write_records(pr, records, run_id=RUN_ID, raw=None):
    folder = pr.runs / run_id
    folder.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"ts": "2026-12-12T00:00:00+00:00", "role": "developer",
                         "stage": "code", **record}) for record in records]
    (folder / "deprecations.jsonl").write_text("\n".join([*lines, *(raw or [])]) + "\n")


def section(body):
    """The lines of the Deprecated files section, after its heading line."""
    lines = body.splitlines()
    starts = [i for i, line in enumerate(lines)
              if re.fullmatch(r"(#+ )?Deprecated files:?", line)]
    assert len(starts) == 1, body
    out = []
    for line in lines[starts[0] + 1:]:
        if not line.strip():
            if out:
                break
            continue
        out.append(line)
    return out


def test_equivalent_mutants_render_as_before(pr):
    body = pr({"equivalent_mutants": [{"id": "m.x__mutmut_1", "reason": "a `b` c"}]})
    assert body == ("Task: tasks/001-a.md\n\nMutants approved as equivalent by the human:\n"
                    "- m.x__mutmut_1: `a 'b' c`")


def test_a_deprecated_file_is_listed_as_code_spans(pr):
    write_records(pr, [{"path": "src/old.py", "reason": "replaced by new.py"}])
    body = pr()
    assert body.startswith("Task: tasks/001-a.md")
    assert section(body) == ["- `src/old.py`: `replaced by new.py`"]


def test_the_section_follows_the_equivalent_mutants_without_changing_them(pr):
    write_records(pr, [{"path": "a.py", "reason": "r"}])
    body = pr({"equivalent_mutants": [{"id": "m1", "reason": "same"}]})
    assert "Mutants approved as equivalent by the human:\n- m1: `same`" in body
    assert section(body) == ["- `a.py`: `r`"]


def test_entries_are_deduplicated_by_path_last_reason_wins_first_position_kept(pr):
    write_records(pr, [{"path": "a.py", "reason": "one"}, {"path": "b.py", "reason": "two"},
                       {"path": "a.py", "reason": "three"}])
    assert section(pr()) == ["- `a.py`: `three`", "- `b.py`: `two`"]


def test_more_than_fifty_entries_are_cut_with_a_count(pr):
    write_records(pr, [{"path": f"f{i:03}.py", "reason": "r"} for i in range(60)])
    lines = section(pr())
    items = [line for line in lines if ITEM.fullmatch(line)]
    assert [ITEM.fullmatch(line).group(1) for line in items] \
        == [f"f{i:03}.py" for i in range(MAX_ENTRIES)]
    rest = [line for line in lines if not ITEM.fullmatch(line)]
    assert len(rest) == 1 and re.search(r"\b10 more\b", rest[0])


def test_exactly_fifty_entries_have_no_more_line(pr):
    write_records(pr, [{"path": f"f{i:03}.py", "reason": "r"} for i in range(MAX_ENTRIES)])
    assert all(ITEM.fullmatch(line) for line in section(pr()))


HOSTILE = ["](http://evil)", "<img src=x onerror=alert(1)>", "# heading", "a\n- injected",
           "a\r\n\r\n## h2\n[x](http://evil)", "tick ` and ``` fence", "nul\x00esc\x1b[31m",
           "line sep para"]


@pytest.mark.parametrize("text", HOSTILE)
def test_hostile_reasons_and_paths_stay_inside_their_list_item(pr, text):
    write_records(pr, [{"path": f"p/{text}", "reason": text}, {"path": "ok.py", "reason": "ok"}])
    body = pr()
    lines = section(body)
    assert len(lines) == 2
    assert all(ITEM.fullmatch(line) for line in lines), lines
    assert lines[1] == "- `ok.py`: `ok`"
    assert not any(c in body for c in "\x00\x1b  \r")
    outside = re.sub(r"`[^`]*`", "", body)
    assert "](" not in outside and "<img" not in outside
    assert [line for line in body.splitlines() if not line.startswith(("Task:", "- ", "Deprecated"))
            and line.strip()] == []


def test_backticks_become_apostrophes(pr):
    write_records(pr, [{"path": "a`b.py", "reason": "x`y``z"}])
    assert section(pr()) == ["- `a'b.py`: `x'y''z`"]


def test_long_reasons_and_paths_are_truncated(pr):
    write_records(pr, [{"path": "p" * 5000, "reason": "r" * 5000}])
    (line,) = section(pr())
    path, reason = ITEM.fullmatch(line).groups()
    assert MAX_PATH_SHOWN - 3 <= len(path) <= MAX_PATH_SHOWN
    assert MAX_REASON_SHOWN - 3 <= len(reason) <= MAX_REASON_SHOWN


def test_the_section_holds_nothing_but_escaped_path_and_reason(pr):
    write_records(pr, [{"path": "a.py", "reason": "r", "role": "SECRET-ROLE",
                        "stage": "SECRET-STAGE", "extra": "SECRET-EXTRA"}])
    body = pr()
    assert "SECRET" not in body and "2026-12-12" not in body


# C. where the list comes from, and everything that must stay silent

def assert_no_section(body):
    assert "Deprecated files" not in body
    assert body == "Task: tasks/001-a.md"


def test_no_file_no_section_and_the_pr_is_created(pr):
    assert_no_section(pr())


def test_an_empty_file_gives_no_section(pr):
    write_records(pr, [])
    assert_no_section(pr())


def test_bad_lines_and_wrong_shapes_are_skipped_but_good_records_stay(pr):
    write_records(pr, [{"path": "a.py", "reason": "r"}, {"path": 5, "reason": "r"},
                       {"path": "b.py"}, {"reason": "no path"}, {"path": "", "reason": "r"},
                       {"path": "c.py", "reason": ["x"]}],
                  raw=["not json", "[1, 2]", "null", '"str"', "{"])
    assert section(pr()) == ["- `a.py`: `r`"]


def test_only_bad_content_gives_no_section(pr):
    folder = pr.runs / RUN_ID
    folder.mkdir(parents=True)
    (folder / "deprecations.jsonl").write_bytes(b"\xff\xfe\x00 not json\n[]\n")
    assert_no_section(pr())


def test_an_unreadable_file_gives_no_section(pr):
    write_records(pr, [{"path": "a.py", "reason": "r"}])
    path = pr.runs / RUN_ID / "deprecations.jsonl"
    path.chmod(0)
    try:
        if os.access(path, os.R_OK):
            pytest.skip("permissions are not enforced for this user")
        assert_no_section(pr())
    finally:
        path.chmod(0o600)


def test_a_directory_in_place_of_the_file_gives_no_section(pr):
    (pr.runs / RUN_ID / "deprecations.jsonl").mkdir(parents=True)
    assert_no_section(pr())


def test_a_symlinked_file_is_not_followed(pr, tmp_path):
    elsewhere = tmp_path / "elsewhere.jsonl"
    elsewhere.write_text(json.dumps({"path": "a.py", "reason": "r"}) + "\n")
    (pr.runs / RUN_ID).mkdir(parents=True)
    (pr.runs / RUN_ID / "deprecations.jsonl").symlink_to(elsewhere)
    assert_no_section(pr())


def test_a_symlinked_run_folder_is_not_followed(pr, tmp_path):
    real = tmp_path / "real-run"
    real.mkdir()
    (real / "deprecations.jsonl").write_text(json.dumps({"path": "a.py", "reason": "r"}) + "\n")
    pr.runs.mkdir()
    (pr.runs / RUN_ID).symlink_to(real, target_is_directory=True)
    assert_no_section(pr())


@pytest.mark.parametrize("run_id", ["", "../planted", "a/b", ".hidden", "-x", "a b", "x" * 129,
                                    "a\nb", "/abs"])
def test_an_invalid_run_id_reads_nothing(pr, monkeypatch, tmp_path, run_id):
    (pr.runs.parent / "planted").mkdir()
    (pr.runs.parent / "planted" / "deprecations.jsonl").write_text(
        json.dumps({"path": "a.py", "reason": "r"}) + "\n")
    write_records(pr, [{"path": "a.py", "reason": "r"}], run_id="x" * 128)
    monkeypatch.setenv("FACTORY_RUN_ID", run_id)
    assert_no_section(pr())


def test_a_longest_valid_run_id_is_read(pr, monkeypatch):
    run_id = "A" + "b._-" * 31 + "ccc"
    assert len(run_id) == 128
    write_records(pr, [{"path": "a.py", "reason": "r"}], run_id=run_id)
    monkeypatch.setenv("FACTORY_RUN_ID", run_id)
    assert section(pr()) == ["- `a.py`: `r`"]


def test_without_a_run_id_in_the_environment_nothing_is_read(pr, monkeypatch):
    write_records(pr, [{"path": "a.py", "reason": "r"}])
    monkeypatch.delenv("FACTORY_RUN_ID")
    assert_no_section(pr())


def test_the_runs_dir_defaults_to_the_repo_runs_folder(pr, monkeypatch, tmp_path):
    monkeypatch.delenv("FACTORY_RUNS_DIR")
    monkeypatch.setattr(run_dirs, "REPO_ROOT", tmp_path / "repo")
    folder = tmp_path / "repo" / ".runs" / RUN_ID
    folder.mkdir(parents=True)
    (folder / "deprecations.jsonl").write_text(json.dumps({"path": "a.py", "reason": "r"}) + "\n")
    assert section(pr()) == ["- `a.py`: `r`"]


# D. review fixes: the reader opens the run folder as a directory, without a race

@pytest.fixture
def opens(monkeypatch):
    """Every os.open of ports' module: (path, flags, dir_fd)."""
    seen, real = [], os.open

    def spy(path, flags, mode=0o777, *, dir_fd=None):
        seen.append((os.fspath(path), flags, dir_fd))
        return real(path, flags, mode, dir_fd=dir_fd)
    monkeypatch.setattr(ports.os, "open", spy)
    return seen


def test_the_run_folder_is_opened_as_a_directory_without_following_links(pr, opens):
    write_records(pr, [{"path": "a.py", "reason": "r"}])
    assert section(pr()) == ["- `a.py`: `r`"]
    folder = [o for o in opens if o[0] == str(pr.runs / RUN_ID)]
    assert folder, opens
    path, flags, dir_fd = folder[0]
    assert flags & os.O_DIRECTORY and flags & os.O_NOFOLLOW and dir_fd is None


def test_the_file_is_opened_relative_to_the_folder_descriptor_without_following_links(pr, opens):
    write_records(pr, [{"path": "a.py", "reason": "r"}])
    pr()
    files = [o for o in opens if o[0] == "deprecations.jsonl"]
    assert files, opens
    path, flags, dir_fd = files[0]
    assert dir_fd is not None and flags & os.O_NOFOLLOW
    assert not [o for o in opens if o[0].endswith("deprecations.jsonl") and o[0] != path]


def test_a_relative_runs_dir_is_made_absolute_when_the_reader_runs(
        pr, opens, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FACTORY_RUNS_DIR", "rel-runs")
    folder = tmp_path / "rel-runs" / RUN_ID
    folder.mkdir(parents=True)
    (folder / "deprecations.jsonl").write_text(json.dumps({"path": "a.py", "reason": "r"}) + "\n")
    assert section(pr()) == ["- `a.py`: `r`"]
    (path, *_), = [o for o in opens if o[0].endswith(RUN_ID)]
    assert path == os.path.abspath("rel-runs") + "/" + RUN_ID


def test_claude_and_ports_resolve_a_relative_runs_dir_to_the_same_folder(
        pr, opens, monkeypatch, tmp_path):
    from infrastructure.llm import claude
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FACTORY_RUNS_DIR", "rel-runs")
    mcp = claude.mcp_config("po", "spec", tmp_path, tmp_path, tmp_path / "runs.json")
    claude_side = mcp["mcpServers"]["box"]["env"]["FACTORY_RUNS_DIR"]
    folder = tmp_path / "rel-runs" / RUN_ID
    folder.mkdir(parents=True)
    (folder / "deprecations.jsonl").write_text(json.dumps({"path": "a.py", "reason": "r"}) + "\n")
    pr()
    (path, *_), = [o for o in opens if o[0].endswith(RUN_ID)]
    assert claude_side == os.path.abspath("rel-runs") and path == f"{claude_side}/{RUN_ID}"


# E. review fix m2: paths dropped because they exist nowhere are logged, and all dropped is refused

def events(logs_dir):
    text = (logs_dir / "debug.log").read_text(encoding="utf-8")
    return [line.split(" orchestrator: ", 1)[1] for line in text.splitlines()]


def test_the_event_and_its_counter_are_in_the_log_vocabulary():
    from infrastructure import logs
    assert "commit_paths_dropped" in logs.EVENTS and "count" in logs.COUNTERS


def test_dropped_paths_are_logged_with_their_count_and_the_rest_is_committed(repo, logs_dir):
    from infrastructure import logs
    (repo / "other.py").write_text("changed\n")
    with logs.to_files():
        LocalPorts().commit(str(repo), "edit", ["never-existed.py", "ghost.py", "other.py"])
    assert committed(repo) == ["M\tother.py"]
    dropped = [line for line in events(logs_dir) if line.startswith("commit_paths_dropped")]
    assert dropped == ["commit_paths_dropped count=2"]
    assert "never-existed" not in (logs_dir / "debug.log").read_text()


def test_nothing_is_logged_when_no_path_is_dropped(repo, logs_dir):
    from infrastructure import logs
    (repo / "other.py").write_text("changed\n")
    with logs.to_files():
        LocalPorts().commit(str(repo), "edit", ["other.py"])
    assert not [line for line in events(logs_dir) if line.startswith("commit_paths_dropped")]


@pytest.mark.parametrize("paths", [["never-existed.py"], ["never-existed.py", "ghost.py"]])
def test_when_every_path_is_dropped_the_commit_fails_instead_of_silently_succeeding(
        repo, logs_dir, paths):
    from infrastructure import logs
    before = git(repo, "rev-parse", "HEAD")
    with logs.to_files(), pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        LocalPorts().commit(str(repo), "edit", paths)
    assert git(repo, "rev-parse", "HEAD") == before
    assert f"commit_paths_dropped count={len(paths)}" in events(logs_dir)


def test_a_removed_tracked_file_is_not_a_dropped_path(repo, logs_dir):
    from infrastructure import logs
    (repo / "old.py").unlink()
    with logs.to_files():
        LocalPorts().commit(str(repo), "remove", ["old.py"])
    assert committed(repo) == ["D\told.py"]
    assert not [line for line in events(logs_dir) if line.startswith("commit_paths_dropped")]
