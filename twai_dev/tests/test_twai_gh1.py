"""test_twai_gh1.py - GH1: local anonymous export for GitHub (twai_dev/tools/twai_export.py). Works on a tiny temp
git repo with a fake author, fake user name and fake PC name: private paths dropped, privacy hits fail the export,
the marker protects other folders, one commit by TWAI. Start: python twai_dev\\tests\\test_twai_gh1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import stat
import subprocess
import sys
import tempfile

import twai_export as EX

fails = []
FAKE_USER, FAKE_PC, FAKE_AUTHOR = "zqfakeuser", "ZQFAKEPC", "Qwertyowner"


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def env():
    e = dict(os.environ, USERNAME=FAKE_USER, COMPUTERNAME=FAKE_PC, USER=FAKE_USER,
             USERPROFILE=os.path.join(tempfile.gettempdir(), FAKE_USER))
    return e


def git(args, cwd, author=None):
    e = dict(os.environ)
    if author:
        e.update(GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL="twai@localhost", GIT_COMMITTER_NAME=author,
                 GIT_COMMITTER_EMAIL="twai@localhost")
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, env=e)
    return r.stdout.decode("utf-8", "replace").strip()


def write(root, rel, text, enc="utf-8"):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding=enc, newline="\n") as f:
        f.write(text)


def commit(src, msg):
    git(["add", "-A"], src)
    git(["commit", "-q", "-m", msg], src, author=FAKE_AUTHOR)


def run(src, out):
    r = subprocess.run([sys.executable, EX.__file__, "--repo", src, "--out", out], capture_output=True, env=env())
    return r.returncode, r.stdout.decode("utf-8", "replace")


def rm(path):
    def force(func, p, _e):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if os.path.isdir(path):
        shutil.rmtree(path, onerror=force)


def bad_case(src, base, rel, text, enc="utf-8"):
    """Commit one bad file, export to a fresh folder, undo the commit. Returns (exit code, output, out exists)."""
    write(src, rel, text, enc)
    commit(src, "bad")
    out = os.path.join(base, "out_bad")
    code, txt = run(src, out)
    git(["reset", "-q", "--hard", "HEAD~1"], src)
    return code, txt, os.path.exists(out)


base = tempfile.mkdtemp(prefix="gh1_test_")
try:
    src, out = os.path.join(base, "src"), os.path.join(base, "src_public")
    os.makedirs(src)
    git(["init", "-q", "-b", "main"], src)
    write(src, "twai_mod/code/twai_core.py", "# tactician core, a bastion on the wall\nX = 1\n")
    write(src, "CLAUDE.md", "Co-Authored-By: Claude <noreply@anthropic.com>\nmail twai@localhost\n")
    write(src, ".gitignore", "__pycache__/\n")
    write(src, "twai_dev/archive/old.py", "old = 1\n")
    write(src, "twai_mod/config.json", '{"game_dir": "x"}\n')
    write(src, "twai_mod/data/big.pack", "PACK\n")
    write(src, "twai_mod/code/twai_units.json", "{}\n")
    write(src, "twai_mod/data/twai_ammo_dei.json", "{}\n")
    write(src, "twai_mod/data/twai_unitsets.json", "{}\n")
    commit(src, "start")

    code, txt = run(src, out)
    check("clean export exits 0", code == 0, txt)
    files = sorted(git(["ls-files"], out).splitlines())
    check("private paths dropped (archive, config, pack, units and ammo json), unitsets kept",
          files == [".gitignore", "CLAUDE.md", "README.md", "twai_mod/code/twai_core.py",
                    "twai_mod/data/twai_unitsets.json"], files)
    with open(os.path.join(out, "README.md"), encoding="utf-8") as f:
        check("README added with the license placeholder", "to be chosen by the owner" in f.read())
    check("exactly one commit with the fixed message",
          git(["log", "--format=%s"], out) == EX.COMMIT_MSG, git(["log", "--format=%s"], out))
    who = git(["log", "-1", "--format=%an <%ae>|%cn <%ce>"], out)
    check("author and committer are TWAI <twai@localhost>", who == "TWAI <twai@localhost>|TWAI <twai@localhost>", who)
    check("marker on disk but not tracked", os.path.isfile(os.path.join(out, EX.MARKER)) and EX.MARKER not in files)
    check("no remote in the export repo", git(["remote"], out) == "")

    write(src, "twai_mod/code/twai_new.py", "Y = 2\n")
    commit(src, "second")
    code, txt = run(src, out)
    files2 = git(["ls-files"], out).splitlines()
    check("re-run replaces the marked export, still one commit",
          code == 0 and "twai_mod/code/twai_new.py" in files2 and git(["rev-list", "--count", "HEAD"], out) == "1",
          txt)

    code, txt, made = bad_case(src, base, "docs/a.md", "made by " + FAKE_AUTHOR + "\n")
    check("history author name in a file fails, no export written", code == 1 and not made and FAKE_AUTHOR in txt, txt)
    sep = "\\"
    code, txt, made = bad_case(src, base, "docs/b.md", "path C:" + sep + "Users" + sep + "somebody" + sep + "x\n")
    check("user path fails the export", code == 1 and "user path" in txt and not made, txt)
    code, txt, made = bad_case(src, base, "docs/c.md", "write to some.one" + "@" + "example.org\n")
    check("foreign mail address fails the export", code == 1 and "mail" in txt and not made, txt)
    code, txt, made = bad_case(src, base, "start/s.ps1", "# run on " + FAKE_PC + "\n", enc="utf-16")
    check("PC name inside a UTF-16 file fails the export", code == 1 and not made, txt)

    other = os.path.join(base, "other")
    write(other, "keep.txt", "owner file\n")
    code, txt = run(src, other)
    check("folder without marker refused and left untouched",
          code == 2 and os.path.isfile(os.path.join(other, "keep.txt")) and not os.path.isdir(os.path.join(other, ".git")),
          txt)
    code, txt = run(src, os.path.join(src, "pub"))
    check("target inside the private repo refused", code == 2 and not os.path.exists(os.path.join(src, "pub")), txt)
    code, txt = run(src, base)
    check("target that contains the private repo refused", code == 2 and os.path.isdir(src), txt)
finally:
    rm(base)

print("RESULT: " + ("all checks passed" if not fails else "FAILED (%d)" % len(fails)))
sys.exit(len(fails))
