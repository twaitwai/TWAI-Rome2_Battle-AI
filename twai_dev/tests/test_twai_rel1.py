"""test_twai_rel1.py - REL1: the release builder (twai_dev/tools/twai_release.py) on a small temp git repo.
Checks: zip built with the version in its name, required files in, dev files and untracked files out, the pack renamed
and checked (no scripting.lua), planted private data aborts, the --source tree. Nothing goes online.
Start: python twai_dev\\tests\\test_twai_rel1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os
import subprocess
import tempfile
import zipfile

import twai_packbuild as PB
import twai_release as R

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LUA = [src for _inner, src in PB.FILES]


def git(args, cwd):
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=T", "-c", "user.email=t@localhost"]
                       + args, cwd=cwd, capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return r.stdout


def put(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def make_repo(root):
    """A small repo: player files, dev files, the 5 Lua pack sources (committed bytes of the real repo), a pack."""
    git(["init", "-q"], root)
    files = {
        "1 Install TWAI.bat": "@echo off\ncd /d \"%~dp0twai_mod\\start\"\npython twai_install.py\n:end\npause\n",
        "2 Start TWAI.bat": "@echo off\npowershell -File \"%~dp0twai_mod\\start\\twai_start3.ps1\"\n",
        "ANLEITUNG.md": "# Anleitung\n", "GUIDE.md": "# Guide\n", "README.md": "# TWAI\n",
        "README_de.md": "# TWAI deutsch\n", "docs/public/faq.md": "# FAQ\n",
        "CLAUDE.md": "# dev rules\n", "HANDOFF.md": "handoff\n", ".gitignore": "*.pyc\n",
        "twai_mod/config.json": "{}\n", "twai_mod/requirements.txt": "pillow  # import: PIL\n",
        "twai_mod/REQUIREMENTS.md": "# req\n",
        "twai_mod/start/twai_install.py": "import os\nMAPDUMP = os.path.join('twai_dev', 'tools', 'twai_mapdump.py')\n",
        "twai_mod/start/twai_start3.ps1": "$x = 1\n& python \"$code\\twai_general2.py\"\n",
        "twai_mod/code/twai_general2.py": "import twai_helper\nDATA = 'twai_stuff.json'\n",
        "twai_mod/code/twai_helper.py": "X = 1\n", "twai_mod/code/twai_exec.py": "Y = 2\n",
        "twai_mod/code/twai_lonely.py": "\"\"\"named nowhere\"\"\"\n",
        "twai_mod/code/scripting.lua": "-- old DeI copy\n",
        "twai_mod/data/twai_stuff.json": "{\"a\": 1}\n",
        "twai_dev/tools/twai_mapdump.py": "import os\n", "twai_dev/tools/twai_other.py": "Z = 3\n",
        "twai_dev/tests/test_x.py": "print('x')\n", "twai_dev/tests/prof.out": "profile\n",
        "twai_dev/docs/karte/a.md": "# map doc\n", "twai_dev/archive/old.py": "old\n",
    }
    for rel, data in files.items():
        put(root, rel, data)
    for src in LUA:
        put(root, "twai_mod/code/" + src, git(["show", "HEAD:twai_mod/code/" + src], REPO))
    git(["add", "-A"], root)
    git(["commit", "-q", "-m", "t"], root)
    put(root, "twai_mod/code/untracked_note.txt", "not tracked\n")
    pack = os.path.join(root, *R.PACK_SRC.split("/"))
    os.makedirs(os.path.dirname(pack), exist_ok=True)
    PB.write_pack(pack, PB.sources(os.path.join(root, "twai_mod", "code")))
    return pack


def run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(args)
    return rc, buf.getvalue()


def commit_plant(root, rel, data):
    put(root, rel, data)
    git(["add", "-A"], root)
    git(["commit", "-q", "-m", "plant"], root)


with tempfile.TemporaryDirectory(prefix="twai_rel1_test_") as tmp:
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    pack = make_repo(repo)
    out = os.path.join(tmp, "out")
    rc, log = run(["--repo", repo, "--out", out, "--version", "9.9.9-test", "--source"])
    zpath = os.path.join(out, "TWAI_Rome2_9.9.9-test.zip")
    check("clean repo: builder exits 0", rc == 0, log[-600:])
    check("zip built with the version in its name", os.path.isfile(zpath), os.listdir(out) if os.path.isdir(out) else out)
    zdata = {}
    if os.path.isfile(zpath):
        with zipfile.ZipFile(zpath) as z:
            zdata = {n: z.read(n) for n in z.namelist()}
    names = list(zdata)
    rels = {n.split("/", 1)[1] for n in names if "/" in n}
    check("every entry sits in the top folder TWAI_Rome2/", names and all(n.startswith("TWAI_Rome2/") for n in names))
    need = ["1 Install TWAI.bat", "2 Start TWAI.bat", "ANLEITUNG.md", "GUIDE.md", "NOTICE.md", "README.md",
            "README_de.md", "docs/public/faq.md", "twai_mod/config.json", "twai_mod/requirements.txt",
            "twai_mod/REQUIREMENTS.md", "twai_mod/code/twai_general2.py", "twai_mod/start/twai_install.py", "twai_mod/data/twai_stuff.json"]
    check("required player files are in", all(r in rels for r in need), [r for r in need if r not in rels])
    check("pack shipped as TWAI_Claude_Rome2.pack, not as _new", R.PACK_DEST in rels and R.PACK_SRC not in rels)

    with open(pack, "rb") as f:
        check("pack bytes in the zip equal the built pack", zdata.get("TWAI_Rome2/" + R.PACK_DEST) == f.read())
    out_list = ["CLAUDE.md", "HANDOFF.md", "twai_dev/tests/test_x.py", "twai_dev/tests/prof.out",
                "twai_dev/docs/karte/a.md", "twai_dev/archive/old.py", "twai_mod/code/scripting.lua", ".gitignore"]
    check("dev files, prof.out and the old scripting.lua stay out", not any(r in rels for r in out_list),
          [r for r in out_list if r in rels])
    check("untracked files never go in", "twai_mod/code/untracked_note.txt" not in rels)
    check("the installer's mapdump tool is in, other tools are not",
          "twai_dev/tools/twai_mapdump.py" in rels and "twai_dev/tools/twai_other.py" not in rels)
    bat = zdata.get("TWAI_Rome2/1 Install TWAI.bat", b"")
    check("batch files get CRLF line ends in the zip", bat.count(b"\n") == bat.count(b"\r\n") > 0)
    notice = zdata.get("TWAI_Rome2/NOTICE.md").decode("utf-8")
    check("NOTICE draft: unofficial, no derived values, built on the player's PC, MIT (REL2)",
          "unofficial" in notice and "no values derived from them" in notice
          and "on your PC" in notice and "MIT" in notice)
    check("report lists the unreached module and the game data", "twai_lonely.py" in log and "DATA" in log)
    pub = os.path.join(out, "public_repo")
    have = lambda rel: os.path.isfile(os.path.join(pub, *rel.split("/")))   # noqa: E731
    check("--source tree: tests, tools, docs/public, README_de.md and the marker are in",
          all(have(r) for r in ["twai_dev/tests/test_x.py", "twai_dev/tools/twai_other.py", "docs/public/faq.md",
                                "README_de.md", R.MARKER]))
    check("--source tree: no CLAUDE.md, no pack, no prof.out, no .git",
          not have("CLAUDE.md") and not have(R.PACK_DEST) and not have("twai_dev/tests/prof.out")
          and not os.path.isdir(os.path.join(pub, ".git")))

    # planted private data: every one aborts with exit 1 and writes no zip
    plants = [("a mail address", "twai_mod/code/notes.md", "contact: someone" + "@" + "example.org\n"),
              ("a user folder", "twai_mod/code/paths.md", "C:" + "\\Users\\" + "fakeperson\\Documents\n"),
              ("a mail in a UTF-16 file", "twai_mod/data/w16.txt", ("x " + "a.b" + "@" + "mail.example.com").encode("utf-16")),
              ("a PC name in a binary", "twai_mod/start/blob.bin", b"\x00\x01" + ("DESKTOP-" + "AB12CD9").encode() + b"\x00"),
              ("an API key", "twai_mod/code/k.txt", "key = " + "sk-" + "ant-" + "abcdefghijklmnop\n")]
    for i, (what, rel, data) in enumerate(plants):
        commit_plant(repo, rel, data)
        o = os.path.join(tmp, "out_plant%d" % i)
        rc, log = run(["--repo", repo, "--out", o, "--version", "p%d" % i])
        check("planted %s aborts the build, nothing written" % what, rc == 1 and not os.path.exists(o), (rc, log[-300:]))
        git(["rm", "-q", rel], repo)
        git(["commit", "-q", "-m", "unplant"], repo)
    commit_plant(repo, "twai_mod/code/w.md", "made by zyxwqperson\n")
    rc, _log = run(["--repo", repo, "--out", os.path.join(tmp, "o_tok"), "--version", "t", "--token", "zyxwqperson"])
    check("a private word given with --token aborts", rc == 1)
    rc, _log = run(["--repo", repo, "--out", os.path.join(tmp, "o_tok2"), "--version", "t"])
    check("allowed words and placeholders stay clean (same repo without --token builds)", rc == 0, _log[-300:])

    # pack checks
    ents = PB.sources(os.path.join(repo, "twai_mod", "code")) + [("campaigns\\main_rome\\scripting.lua", b"-- dei")]
    bad = os.path.join(tmp, "bad.pack")
    PB.write_pack(bad, ents)
    rc, log = run(["--repo", repo, "--out", os.path.join(tmp, "o_bad"), "--version", "b", "--pack", bad])
    check("a pack with scripting.lua aborts with exit 2", rc == 2 and "scripting" in log, (rc, log[-300:]))
    ents = [(i, (d + b"\n-- changed") if i.endswith("twai_boot.lua") else d)
            for i, d in PB.sources(os.path.join(repo, "twai_mod", "code"))]
    PB.write_pack(bad, ents)
    rc, _log = run(["--repo", repo, "--out", os.path.join(tmp, "o_bad2"), "--version", "b", "--pack", bad])
    check("a pack that differs from the HEAD Lua sources aborts with exit 2", rc == 2)
    rc, _log = run(["--repo", repo, "--out", os.path.join(tmp, "o_v"), "--version", "bad version!"])
    check("a version with spaces or signs is refused", rc == 3)

check("excluded(): pyc, __pycache__ and scripting copies", R.excluded("twai_mod/code/__pycache__/a.cpython-314.pyc")
      and R.excluded("twai_mod/code/x.pyc") and R.excluded("twai_mod/code/scripting_dei.lua")
      and not R.excluded("twai_mod/code/twai_boot.lua"))
hits = R.scan_text("x", "a bastion at C:" + "\\Users\\" + "Public\\Documents, DESKTOP-" + "ZZ99XQ1", ["stion"])
check("scan: bastion and the Public folder pass, a DESKTOP- name is hit",
      [h[1] for h in hits] == ["pc name"], hits)

if fails:
    print("RESULT rel1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT rel1: OK (0 errors)")
