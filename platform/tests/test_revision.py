"""The engine reports the commit it runs, including where git itself cannot be used (a root-owned checkout read by
the service user): the fallback reads the checkout's files."""
from club66_engine import revision

SHA = "0123456789abcdef0123456789abcdef01234567"


def fake_repo(tmp_path, head, refs=None, packed=""):
    g = tmp_path / ".git"
    (g / "refs" / "heads").mkdir(parents=True)
    (g / "HEAD").write_text(head + "\n")
    for name, sha in (refs or {}).items():
        (g / "refs" / "heads" / name).write_text(sha + "\n")
    if packed:
        (g / "packed-refs").write_text(packed)
    f = tmp_path / "engine" / "playout.py"
    f.parent.mkdir()
    f.write_text("")
    return f


def no_git(monkeypatch):
    def refuse(*a, **k):
        raise OSError("git not allowed")
    monkeypatch.setattr(revision.subprocess, "run", refuse)


def test_branch_ref_file(tmp_path, monkeypatch):
    no_git(monkeypatch)
    assert revision.running_revision(fake_repo(tmp_path, "ref: refs/heads/rc", {"rc": SHA})) == SHA


def test_packed_ref_and_detached(tmp_path, monkeypatch):
    no_git(monkeypatch)
    assert revision.running_revision(fake_repo(tmp_path, "ref: refs/heads/x", packed=f"# pack\n{SHA} refs/heads/x\n")) == SHA
    assert revision.running_revision(fake_repo(tmp_path / "d", SHA)) == SHA


def test_unknown_is_none_not_a_guess(tmp_path, monkeypatch):
    no_git(monkeypatch)
    assert revision.running_revision(fake_repo(tmp_path, "ref: refs/heads/missing")) is None
