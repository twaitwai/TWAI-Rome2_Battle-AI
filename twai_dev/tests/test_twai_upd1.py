"""test_twai_upd1.py - UPD1: update check and update install of the start button (twai_mod\\start\\twai_update.py).
Temp folders only: a fake TWAI folder, a fake game folder and fake release zips. The GitHub fetch, the download, the
question, the command runner (git) and the process check are injected. No network, no real git, no real game folder.
Start: python twai_dev\\tests\\test_twai_upd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import datetime
import glob
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(_twaipath.TESTS))
sys.path.insert(0, os.path.join(ROOT, "twai_mod", "start"))
import twai_release as R     # noqa: E402
import twai_update as UP     # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def read(path):
    with open(path, "rb") as f:
        return f.read()


ZIP_URL = UP.DOWNLOAD_PREFIX + "v0.1.4/TWAI_Rome2_0.1.4.zip"
RELEASES = [
    {"draft": True, "tag_name": "v9.9.9", "assets": [{"browser_download_url": UP.DOWNLOAD_PREFIX + "v9.9.9/x.zip"}]},
    {"draft": False, "prerelease": True, "tag_name": "v0.1.4",
     "assets": [{"browser_download_url": UP.DOWNLOAD_PREFIX + "v0.1.4/notes.txt"}, {"browser_download_url": ZIP_URL}]},
]
NEW_FILES = {
    "twai_mod/version.txt": b"0.1.4\n",
    "twai_mod/code/twai_tactics.py": b"new tactics\n",
    "twai_mod/code/twai_new.py": b"brand new\n",
    "twai_mod/config.json": b'{"game_dir": "shipped"}\n',
    "twai_mod/pack/TWAI_Claude_Rome2.pack": b"NEWPACK",
    "2 Start TWAI.bat": b"@echo off\r\n",
}
NOW = lambda: datetime.datetime(2026, 12, 3, 12, 0, 0)   # noqa: E731


def make_zip(path, files, raw=()):
    with zipfile.ZipFile(path, "w") as z:
        for rel, data in files.items():
            z.writestr("TWAI_Rome2/" + rel, data)
        for name, data in raw:
            z.writestr(name, data)
    return path


class World:
    """A fresh fake TWAI folder (version 0.1.3) and game folder under tmp."""

    def __init__(self, tmp, name, data_pack=b"OLDPACK"):
        self.base = os.path.join(tmp, name)
        self.root = os.path.join(self.base, "TWAI_Rome2")
        self.game = os.path.join(self.base, "game")
        put(self.p("twai_mod/version.txt"), "0.1.3\n")
        put(self.p("twai_mod/code/twai_tactics.py"), "old tactics\n")
        put(self.p("twai_mod/code/own_note.py"), "player file\n")
        put(self.p("twai_mod/config.json"), '{"game_dir": "mine"}\n')
        put(self.p("twai_mod/pack/TWAI_Claude_Rome2.pack"), b"OLDPACK")
        put(self.p("2 Start TWAI.bat"), b"@echo off\r\n")
        if data_pack is not None:
            put(self.data_pack, data_pack)
        self.lines, self.asked, self.cmds = [], [], []

    def p(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    @property
    def data_pack(self):
        return os.path.join(self.game, "data", "TWAI_Claude_Rome2.pack")

    def snapshot(self):
        out = {}
        for d, _dirs, names in os.walk(self.base):
            for n in names:
                out[os.path.relpath(os.path.join(d, n), self.base)] = read(os.path.join(d, n))
        return out

    def main(self, answer="j", zsrc=None, fetch=None, runner=None, running=False):
        def ask(prompt):
            self.asked.append(prompt)
            return answer

        def dl(url, dest):
            shutil.copyfile(zsrc, dest)

        def run(args, cwd):
            self.cmds.append(args)
            return runner(args) if runner else (0, "")
        return UP.main(["--root", self.root, "--game", self.game], fetch=fetch or (lambda url: RELEASES),
                       download_fn=dl, ask=ask, run=run, running=lambda: running, now=NOW, say=self.lines.append)


check("switch UPD1_ON defaults to on", UP.UPD1_ON is True)
check("version compare: 0.1.4 > 0.1.3, 0.1.10 > 0.1.9, equal is not newer, v-prefix and suffix ok",
      UP.is_newer("0.1.4", "0.1.3") and UP.is_newer("0.1.10", "0.1.9") and not UP.is_newer("0.1.3", "0.1.3")
      and not UP.is_newer("0.1.3", "0.1.4") and UP.is_newer("v0.2", "0.1.9-test"))
check("version compare: missing or date-hash local counts as older, a date-hash release never wins",
      UP.is_newer("0.1.4", None) and UP.is_newer("0.1.4", "20261202-4f161bb")
      and not UP.is_newer("20261202-4f161bb", "0.1.3"))
check("newest(): drafts skipped, pre-release counts, v stripped, first .zip asset",
      UP.newest(RELEASES) == ("0.1.4", ZIP_URL) and UP.newest([]) is None, UP.newest(RELEASES))

seen = {}


class FakeResp:
    def __init__(self, body):
        self.body = body

    def read(self, n=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(req, timeout=None):
    seen["headers"], seen["timeout"], seen["url"] = req.header_items(), timeout, req.full_url
    return FakeResp(b"[]")


UP.fetch_json(UP.API_URL, urlopen=fake_urlopen)
check("request: only the generic User-Agent header, 5 s timeout, the releases API of the public repo",
      seen.get("headers") == [("User-agent", "TWAI-update-check")] and seen.get("timeout") == 5
      and seen.get("url") == "https://api.github.com/repos/twaitwai/TWAI-Rome2_Battle-AI/releases?per_page=10", seen)
called = []
try:
    UP.download("https://example.com/evil.zip", os.devnull, urlopen=lambda *a, **k: called.append(1))
    refused = False
except ValueError:
    refused = True
check("download(): a foreign address is refused before any request", refused and not called)

with tempfile.TemporaryDirectory(prefix="twai_upd1_test_") as tmp:
    good = make_zip(os.path.join(tmp, "good.zip"), NEW_FILES)

    def boom(url):
        raise OSError("offline")
    w = World(tmp, "offline")
    before = w.snapshot()
    rc = w.main(fetch=boom, zsrc=good)
    check("offline: one 'skipped' line, exit 0, no question, nothing changed",
          rc == 0 and w.lines == [UP.SKIPPED] and not w.asked and w.snapshot() == before, (rc, w.lines))

    w = World(tmp, "equal")
    put(w.p("twai_mod/version.txt"), "0.1.4\n")
    rc = w.main(zsrc=good)
    w2 = World(tmp, "noop")   # unknown local version, zip equal to the folder: no file changes, no restart loop
    put(w2.p("twai_mod/version.txt"), "20261202-abc\n")
    same = make_zip(os.path.join(tmp, "same.zip"), {"twai_mod/version.txt": b"20261202-abc\n",
                                                    "twai_mod/code/twai_tactics.py": b"old tactics\n"})
    before = w2.snapshot()
    rc2 = w2.main(zsrc=same)
    check("same version: OK line, exit 0, no question; an update that changes no file exits 0 (no restart loop)",
          rc == 0 and w.lines == ["OK    TWAI version 0.1.4 (newest)"] and not w.asked
          and rc2 == 0 and w2.asked and w2.snapshot() == before and UP.DONE not in w2.lines, (rc, w.lines, rc2, w2.lines))

    w = World(tmp, "dev")
    put(w.p("CLAUDE.md"), "# dev\n")
    before = w.snapshot()
    rc = w.main(zsrc=good)
    check("dev copy: check only (shows the newest), no question, nothing changed",
          rc == 0 and not w.asked and len(w.lines) == 1 and "dev copy" in w.lines[0] and "0.1.4" in w.lines[0]
          and w.snapshot() == before, (rc, w.lines))

    w = World(tmp, "declined")
    before = w.snapshot()
    rc = w.main(answer="n", zsrc=good)
    check("newer release: English lines, the y/N question (owner 09.12.: English only); answer no changes nothing (exit 0)",
          rc == 0 and len(w.asked) == 1 and "[y/N]" in w.asked[0] and "0.1.4" in w.asked[0]
          and not any(x.startswith("DE:") for x in w.lines) and any(x.startswith("Installed TWAI") for x in w.lines)
          and w.snapshot() == before, (rc, w.lines, w.asked))

    w = World(tmp, "zipok")
    rc = w.main(zsrc=good)
    check("zip update: exit 3, 'start again' line, changed and new files written, version.txt is the new one",
          rc == 3 and w.lines[-1] == UP.DONE and read(w.p("twai_mod/code/twai_tactics.py")) == b"new tactics\n"
          and read(w.p("twai_mod/code/twai_new.py")) == b"brand new\n" and UP.local_version(w.root) == "0.1.4",
          (rc, w.lines))
    check("zip update: existing config.json kept, no file deleted",
          read(w.p("twai_mod/config.json")) == b'{"game_dir": "mine"}\n' and os.path.isfile(w.p("twai_mod/code/own_note.py")))
    bdir = os.path.join(w.root, "_update_backup", "0.1.3_20261203_120000")
    check("zip update: backup holds the old files at the same paths, unchanged files not copied",
          read(os.path.join(bdir, "twai_mod", "code", "twai_tactics.py")) == b"old tactics\n"
          and read(os.path.join(bdir, "twai_mod", "version.txt")) == b"0.1.3\n"
          and not os.path.exists(os.path.join(bdir, "2 Start TWAI.bat"))
          and not os.path.exists(os.path.join(bdir, "twai_mod", "config.json")),
          os.listdir(os.path.join(w.root, "_update_backup")) if os.path.isdir(os.path.join(w.root, "_update_backup")) else "none")
    baks = glob.glob(w.data_pack + ".bak_*")
    check("game pack equal to the old shipped pack: replaced, old one kept as .bak_<date> (copy_pack, like install)",
          read(w.data_pack) == b"NEWPACK" and len(baks) == 1 and read(baks[0]) == b"OLDPACK", baks)

    w = World(tmp, "workshop", data_pack=b"WORKSHOPPACK")
    rc = w.main(zsrc=good)
    baks = glob.glob(w.data_pack + ".bak_*")
    check("INST1 fix 09.12.: a foreign game pack (Workshop, own copy) is replaced too, one backup, update done",
          rc == 3 and read(w.data_pack) == b"NEWPACK" and len(baks) == 1 and read(baks[0]) == b"WORKSHOPPACK"
          and any("Game pack replaced" in x for x in w.lines), (rc, w.lines))

    w = World(tmp, "samepack", data_pack=b"NEWPACK")
    w.main(zsrc=good)
    check("INST1 fix 09.12.: a game pack equal to the new one stays untouched, no backup",
          read(w.data_pack) == b"NEWPACK" and not glob.glob(w.data_pack + ".bak_*"))

    w = World(tmp, "nopack", data_pack=None)
    os.makedirs(os.path.join(w.game, "data"))
    w.main(zsrc=good)
    check("INST1 fix 09.12.: no game pack yet: the new one is copied", read(w.data_pack) == b"NEWPACK")

    w = World(tmp, "locked", data_pack=b"FOREIGN")
    real = os.replace

    def locked_replace(a, b):
        if str(a).endswith("TWAI_Claude_Rome2.pack"):
            raise PermissionError("in use")
        return real(a, b)
    os.replace = locked_replace
    try:
        rc = w.main(zsrc=good)
    finally:
        os.replace = real
    check("INST1 fix 09.12.: a locked game pack: message, old pack kept, no leftover files, update still exit 3",
          rc == 3 and read(w.data_pack) == b"FOREIGN" and any("Game pack not replaced" in x for x in w.lines)
          and not glob.glob(w.data_pack + ".*"), (rc, w.lines))

    w = World(tmp, "running")
    rc = w.main(zsrc=good, running=True)
    check("Rome 2 running: game pack not replaced, message, files still updated",
          rc == 3 and read(w.data_pack) == b"OLDPACK" and any("Rome 2 is running" in x for x in w.lines)
          and read(w.p("twai_mod/code/twai_tactics.py")) == b"new tactics\n", w.lines)

    bad_zips = {
        "not a zip": put(os.path.join(tmp, "junk.zip"), b"this is no zip") or os.path.join(tmp, "junk.zip"),
        "no twai_tactics.py": make_zip(os.path.join(tmp, "nomarker.zip"),
                                       {k: v for k, v in NEW_FILES.items() if "tactics" not in k}),
        "a ../ member": make_zip(os.path.join(tmp, "dotdot.zip"), NEW_FILES,
                                 raw=[("TWAI_Rome2/../../evil.txt", b"evil")]),
    }
    for what, zpath in bad_zips.items():
        w = World(tmp, "bad_" + what.replace(" ", "_").replace("/", "").replace(".", ""))
        before = w.snapshot()
        rc = w.main(zsrc=zpath)
        check("bad zip (%s): refused, exit 1, nothing changed" % what,
              rc == 1 and w.snapshot() == before and not os.path.exists(os.path.join(tmp, "evil.txt"))
              and any("Nothing changed" in x for x in w.lines), (rc, w.lines))

    def git_runner(dirty=False, pull_rc=0, remote="https://github.com/twaitwai/TWAI-Rome2_Battle-AI.git", moves=True):
        head = ["aaa"]

        def run(args):
            if args[:2] == ["git", "rev-parse"]:
                return 0, head[0] + "\n"
            if args[:2] == ["git", "pull"] and moves and not pull_rc:
                head[0] = "bbb"
            if args[:2] == ["git", "remote"]:
                return 0, remote + "\n"
            if args[:2] == ["git", "status"]:
                return 0, (" M twai_mod/code/twai_tactics.py\n" if dirty else "")
            if args[:2] == ["git", "pull"]:
                return pull_rc, "fatal: not possible to fast-forward" if pull_rc else "Updating a..b"
            return 1, "unexpected"
        return run

    w = World(tmp, "git_dirty")
    os.makedirs(os.path.join(w.root, ".git"))
    rc = w.main(runner=git_runner(dirty=True), zsrc=good)
    check("git clone with changed tracked files: refused, no pull, exit 0",
          rc == 0 and ["git", "pull", "--ff-only"] not in w.cmds and any("No update" in x for x in w.lines)
          and read(w.p("twai_mod/code/twai_tactics.py")) == b"old tactics\n", (rc, w.cmds))
    w = World(tmp, "git_clean")
    os.makedirs(os.path.join(w.root, ".git"))
    rc = w.main(runner=git_runner(), zsrc=good)
    w2 = World(tmp, "git_nothing")
    os.makedirs(os.path.join(w2.root, ".git"))
    rc2 = w2.main(runner=git_runner(moves=False), zsrc=good)
    check("git clone, clean tree: git pull --ff-only runs, no zip copy, exit 3; HEAD unchanged after the pull: exit 0",
          rc == 3 and ["git", "pull", "--ff-only"] in w.cmds and w.lines[-1] == UP.DONE
          and read(w.p("twai_mod/code/twai_tactics.py")) == b"old tactics\n"
          and rc2 == 0 and ["git", "pull", "--ff-only"] in w2.cmds and UP.DONE not in w2.lines,
          (rc, w.cmds, w.lines, rc2, w2.lines))
    w = World(tmp, "git_fail")
    os.makedirs(os.path.join(w.root, ".git"))
    rc = w.main(runner=git_runner(pull_rc=1), zsrc=good)
    check("git pull fails: message, exit 1", rc == 1 and any("git pull failed" in x for x in w.lines), (rc, w.lines))
    w = World(tmp, "git_foreign")
    os.makedirs(os.path.join(w.root, ".git"))
    rc = w.main(runner=git_runner(remote="https://example.com/fork.git"), zsrc=good)
    check("git copy of another origin: no question, no pull, exit 0",
          rc == 0 and not w.asked and ["git", "pull", "--ff-only"] not in w.cmds, (rc, w.cmds, w.lines))

check("release tool writes the same version.txt path the update reads (content checked in test_twai_rel1)",
      R.VERSION_REL == UP.VERSION_REL == "twai_mod/version.txt")
ps1 = open(os.path.join(ROOT, "twai_mod", "start", "twai_start3.ps1"), encoding="utf-8").read()
i_pre, i_hook, i_cont = ps1.find("Pre-check"), ps1.find('Join-Path $PSScriptRoot "twai_update.py"'), ps1.find("Continue? [Y/n]")
check("start script: UPD1 hook after the pre-check and before 'Continue? [Y/n]', exit code 3 ends the start",
      0 <= i_pre < i_hook < i_cont and "--root (Split-Path $mod -Parent)" in ps1[i_hook:i_cont]
      and "$LASTEXITCODE -eq 3" in ps1[i_hook:i_cont], (i_pre, i_hook, i_cont))

if fails:
    print("RESULT upd1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT upd1: OK (0 errors)")
