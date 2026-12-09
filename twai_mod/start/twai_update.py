"""twai_update.py - UPD1 (owner 03.12.2026): update check and update install, run by "2 Start TWAI.bat" (twai_start3.ps1)
right after the pre-check.

1. Local version: <root>\\twai_mod\\version.txt (written by twai_release.py). Missing or not dotted numbers = unknown,
   which counts as older than any release (0.1.3 and older shipped without the file).
2. Newest version: the GitHub API list of releases of the public repo (pre-releases count, drafts do not). Version = tag
   without the leading "v", zip = the first asset ending .zip. One request, urllib, 5 s timeout, only a generic
   User-Agent. No internet or any error: one line, exit 0. The start never waits on this.
3. Equal or newer local version: one OK line. The development copy (CLAUDE.md or twai_dev\\docs\\STAND.md): check only.
4. Newer release: the player is asked (j, ja, y, yes). No: nothing changes.
   git clone of the public repo: refused when tracked files are changed, else git pull --ff-only.
   A .git folder with another origin: no update (the owner of that copy updates it with git).
   ZIP install: download (only from the repo's release download address, at most 100 MB), check the zip (top folder
   TWAI_Rome2/, twai_tactics.py inside, no absolute paths, no "..", else nothing changes), back up every file that
   will change to <root>\\_update_backup\\<old version>_<yyyymmdd_hhmmss>\\ (same relative paths), then copy the new
   files over the folder. An existing twai_mod\\config.json is kept. No file is ever deleted.
   Game pack: like the install (twai_install.copy_pack): <game>\\data\\TWAI_Claude_Rome2.pack is always replaced when it
   differs from the shipped one (old one kept as .bak_<date>), unless Rome 2 is running (message).
Switch UPD1_ON (off: no check, exit 0). Every side effect is injectable (main keyword arguments) for the test.
Start: python twai_mod\\start\\twai_update.py --root <TWAI folder> --game <game folder>
Exit code: 0 nothing to do (offline, newest, declined, refused, or the update changed no file / git pulled nothing, so a
release with a non-numeric version.txt cannot cause a restart loop), 1 update failed, 3 update done (start again).
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import twai_install as I     # noqa: E402  INST1: copy_pack reused (same pack rule as the install)
import twai_uninstall as U   # noqa: E402  UNINST1 helpers reused: dev_copy, game_running, YES

UPD1_ON = True

REPO = "twaitwai/TWAI-Rome2_Battle-AI"
API_URL = "https://api.github.com/repos/%s/releases?per_page=10" % REPO
DOWNLOAD_PREFIX = "https://github.com/%s/releases/download/" % REPO
USER_AGENT = "TWAI-update-check"
TIMEOUT = 5            # seconds, the check
DOWNLOAD_TIMEOUT = 30  # seconds per read, the zip download
MAX_JSON = 2 * 1024 * 1024
MAX_ZIP = 100 * 1024 * 1024
TOP = "TWAI_Rome2/"
MARKER = TOP + "twai_mod/code/twai_tactics.py"
VERSION_REL = "twai_mod/version.txt"   # same path as twai_release.VERSION_REL
CONFIG_REL = "twai_mod/config.json"    # never overwritten
PACK = "TWAI_Claude_Rome2.pack"
PACK_REL = "twai_mod/pack/" + PACK
BACKUP_DIR = "_update_backup"
UNKNOWN = "unknown (0.1.3 or older)"
EXIT_FAILED = 1
EXIT_DONE = 3
RE_VERSION = re.compile(r"(\d+(?:\.\d+)+)(?:[-+][A-Za-z0-9._-]*)?")

SKIPPED = "update check skipped (no internet or GitHub not reachable)"
DONE = "Update fertig. Bitte '2 Start TWAI.bat' neu starten. / Update done. Please start '2 Start TWAI.bat' again."


def parse_version(text):
    """(0, 1, 4) for "0.1.4" or "v0.1.4-rc"; None for anything else (a date-hash build name counts as unknown)."""
    if not text:
        return None
    t = text.strip()
    if t[:1] in ("v", "V"):
        t = t[1:]
    m = RE_VERSION.fullmatch(t)
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def is_newer(new, old):
    """True when version text new is above old. An unknown old version counts as older; an unknown new never wins."""
    pn = parse_version(new)
    if pn is None:
        return False
    po = parse_version(old)
    if po is None:
        return True
    n = max(len(pn), len(po))
    return pn + (0,) * (n - len(pn)) > po + (0,) * (n - len(po))


def local_version(root):
    """The text of <root>\\twai_mod\\version.txt (first line), None when missing or empty."""
    p = os.path.join(root, *VERSION_REL.split("/"))
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            t = f.readline().strip()
    except OSError:
        return None
    return t or None


def fetch_json(url, urlopen=urllib.request.urlopen):
    """GET url as JSON. Only header: the generic User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read(MAX_JSON).decode("utf-8"))


def newest(releases):
    """(version, zip url or None) of the release with the highest version that is not a draft (the first such one when no
    version is numeric), None when there is none."""
    found = []
    for rel in releases:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        tag = str(rel.get("tag_name") or "").strip()
        if not tag:
            continue
        version = tag[1:] if tag[:1] in ("v", "V") else tag
        url = None
        for asset in rel.get("assets") or []:
            u = str(asset.get("browser_download_url") or "")
            if u.lower().endswith(".zip"):
                url = u
                break
        found.append((version, url))
    if not found:
        return None
    best = found[0]
    for item in found[1:]:
        if is_newer(item[0], best[0]) and parse_version(item[0]) is not None:
            best = item
    return best


def download(url, dest, urlopen=urllib.request.urlopen, limit=MAX_ZIP):
    """Save url to dest. Only the repo's release download address, at most limit bytes. Raises ValueError/OSError."""
    if not url or not url.startswith(DOWNLOAD_PREFIX):
        raise ValueError("unexpected download address: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=DOWNLOAD_TIMEOUT) as r:
        size = (getattr(r, "headers", None) or {}).get("Content-Length")
        if size and size.isdigit() and int(size) > limit:
            raise ValueError("download too big (%s bytes)" % size)
        total = 0
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise ValueError("download too big (over %d MB)" % (limit // (1024 * 1024)))
                f.write(chunk)


def run_cmd(args, cwd):
    """(exit code, output text) of a command; (None, error text) when it cannot start. git never prompts."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=300, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        return None, str(e)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def member_rel(name):
    """Relative path under TWAI_Rome2/ of a zip member, "" for the top folder itself, None for a bad member."""
    if name.startswith("/") or "\\" in name or ":" in name or not name.startswith(TOP):
        return None
    rel = name[len(TOP):]
    parts = rel.rstrip("/").split("/") if rel else []
    if any(p in ("", ".", "..") for p in parts):
        return None
    return rel


def check_zip(path):
    """(ZipFile, None) when the zip is a TWAI player zip with only safe members, else (None, reason)."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        return None, "not a valid zip (%s)" % e
    names = zf.namelist()
    bad = [n for n in names if member_rel(n) is None]
    if bad:
        zf.close()
        return None, "unsafe or foreign path in the zip: %s" % bad[0]
    if MARKER not in names:
        zf.close()
        return None, "the zip holds no %s" % MARKER
    return zf, None


def plan(zf, root):
    """[(rel, dest, data, exists)] for every zip file that differs from the TWAI folder. config.json stays."""
    out = []
    for info in zf.infolist():
        rel = member_rel(info.filename)
        if not rel or info.is_dir():
            continue
        dest = os.path.join(root, *rel.split("/"))
        exists = os.path.isfile(dest)
        if rel == CONFIG_REL and exists:
            continue
        data = zf.read(info)
        if exists:
            with open(dest, "rb") as f:
                if f.read() == data:
                    continue
        out.append((rel, dest, data, exists))
    return out


def read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text or "unknown").strip("_.") or "unknown"


def update_pack(game, src_pack, new_pack, running, say):
    """Game pack step after the file copy. INST1 fix 09.12.: behaves like the install (twai_install.copy_pack): a pack in
    <game>\\data that differs from the shipped one is replaced, the old one kept as <pack>.bak_<date>; a locked file gives
    a message. src_pack = the shipped pack file in twai_mod\\pack (just updated). Never fails the update."""
    if not game or new_pack is None or not os.path.isfile(src_pack):
        return
    manual = "Copy twai_mod\\pack\\%s into %s yourself." % (PACK, os.path.join(game, "data"))
    dst = os.path.join(game, "data", PACK)
    if running() and os.path.isfile(dst) and not I.same_file(src_pack, dst):
        say("Rome 2 is running: the game pack was not replaced. Close Rome 2, then: " + manual)
        return
    info = {}
    try:
        res = I.copy_pack(game, [src_pack], info=info)
    except OSError as e:
        say("Game pack not replaced (%s). %s" % (e, manual))
        return
    if res == "replaced":
        say("Game pack replaced: %s (old pack in %s)" % (os.path.join(game, "data", PACK), info.get("backup")))
    elif res == "copied":
        say("Game pack copied into %s" % os.path.join(game, "data"))
    elif res == "locked":
        say("Game pack not replaced (file in use, Rome 2 running?). Close Rome 2, then: " + manual)


def zip_update(root, game, url, local, download_fn, running, now, say):
    tmp = tempfile.mkdtemp(prefix="twai_upd1_")
    try:
        zpath = os.path.join(tmp, "twai_update.zip")
        say("Downloading %s ..." % url)
        try:
            download_fn(url, zpath)
        except (OSError, ValueError) as e:
            say("Download failed (%s). Nothing changed." % e)
            return EXIT_FAILED
        zf, why = check_zip(zpath)
        if zf is None:
            say("Update refused: %s. Nothing changed." % why)
            return EXIT_FAILED
        with zf:
            try:
                todo = plan(zf, root)
                new_pack = zf.read(TOP + PACK_REL) if (TOP + PACK_REL) in zf.namelist() else None
            except (OSError, zipfile.BadZipFile, ValueError) as e:
                say("Update refused: the zip cannot be read (%s). Nothing changed." % e)
                return EXIT_FAILED
        if not todo:   # nothing differs (e.g. a release without a numeric version.txt): no restart loop
            say("Your TWAI files already match the newest release. Nothing changed.")
            return 0
        bdir = os.path.join(root, BACKUP_DIR, "%s_%s" % (safe_name(local), now().strftime("%Y%m%d_%H%M%S")))
        try:
            for rel, dest, _data, exists in todo:
                if exists:
                    b = os.path.join(bdir, *rel.split("/"))
                    os.makedirs(os.path.dirname(b), exist_ok=True)
                    shutil.copy2(dest, b)
        except OSError as e:
            say("Backup failed (%s). Nothing changed." % e)
            return EXIT_FAILED
        for rel, dest, data, _exists in todo:
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "wb") as f:
                    f.write(data)
            except OSError as e:
                say("Update stopped at %s (%s). Your old files are in %s" % (rel, e, bdir))
                return EXIT_FAILED
        say("%d files updated, old files backed up in %s" % (len(todo), bdir))
        update_pack(game, os.path.join(root, *PACK_REL.split("/")), new_pack, running, say)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)   # only the own download folder
    say(DONE)
    return EXIT_DONE


def git_update(root, run, say):
    rc, out = run(["git", "status", "--porcelain", "--untracked-files=no"], root)
    if rc is None:
        say("git not found (%s). Update with git yourself." % out.strip())
        return EXIT_FAILED
    if rc != 0:
        say("git status failed: %s" % out.strip()[:300])
        return EXIT_FAILED
    if out.strip():
        say("DE: Du hast TWAI-Dateien geaendert (git). Kein Update. Sichere deine Aenderungen, dann 'git pull'.")
        say("EN: You changed tracked TWAI files (git). No update. Save your changes, then run 'git pull'.")
        return 0
    head = run(["git", "rev-parse", "HEAD"], root)
    rc, out = run(["git", "pull", "--ff-only"], root)
    if rc != 0:
        say("git pull failed: %s" % (out or "").strip()[:300])
        return EXIT_FAILED
    if head[0] == 0 and run(["git", "rev-parse", "HEAD"], root) == head:   # nothing pulled: no restart loop
        say("git pull brought nothing new (the repo is not updated yet). Nothing changed.")
        return 0
    say(DONE)
    return EXIT_DONE


def ask_input(prompt):
    try:
        return input(prompt)
    except EOFError:
        return ""


def main(argv=None, fetch=None, download_fn=None, ask=None, run=None, running=None, now=None, say=print):
    ap = argparse.ArgumentParser(description="UPD1: TWAI update check and update install")
    ap.add_argument("--root", required=True, help="the TWAI folder (parent of twai_mod)")
    ap.add_argument("--game", default=None, help="the Rome 2 game folder")
    a = ap.parse_args(argv)
    if not UPD1_ON:
        say("UPD1: update check off (UPD1_ON = False)")
        return 0
    fetch = fetch or fetch_json
    download_fn = download_fn or download
    ask = ask or ask_input
    run = run or run_cmd
    running = running or U.game_running
    now = now or datetime.datetime.now
    root = os.path.abspath(a.root)
    local = local_version(root)
    shown = local or UNKNOWN
    try:
        found = newest(fetch(API_URL))
    except Exception:   # any network or parse problem: never block the start
        found = None
    if found is None:
        say(SKIPPED)
        return 0
    new, url = found
    if U.dev_copy(root):
        say("TWAI dev copy: version check only, no update (installed %s, newest %s)" % (shown, new))
        return 0
    if not is_newer(new, local):
        say("OK    TWAI version %s (newest)" % shown)
        return 0
    is_git = os.path.exists(os.path.join(root, ".git"))
    if is_git:
        rc, out = run(["git", "remote", "get-url", "origin"], root)
        if rc != 0 or REPO.lower() not in (out or "").lower():
            say("New TWAI version %s. This folder is a git copy of another source: update it with git yourself." % new)
            return 0
    say("DE: Installierte TWAI-Version: %s" % shown)
    say("DE: Neue TWAI-Version auf GitHub: %s" % new)
    say("EN: Installed TWAI version: %s" % shown)
    say("EN: New TWAI version on GitHub: %s" % new)
    answer = ask("Neue Version %s jetzt installieren? / Install the new version %s now? [j/N] " % (new, new))
    if (answer or "").strip().lower() not in U.YES:
        return 0
    if is_git:
        return git_update(root, run, say)
    if not url:
        say("The newest release has no zip. Nothing changed.")
        return EXIT_FAILED
    return zip_update(root, a.game, url, local, download_fn, running, now, say)


if __name__ == "__main__":
    sys.exit(main())
