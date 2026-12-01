"""twai_export.py - GH1: builds the anonymous public copy of TWAI in a NEW local git repo (one commit, author TWAI).

Steps: `git archive HEAD` of the private repo -> drop the EXCLUDE list below -> add README.md if the tree has none
-> privacy scan of every file (fails with a list of hits) -> replace the old export (only a folder this tool made,
recognised by its marker file) -> `git init`, user TWAI <twai@localhost> in that repo only, one commit.
It never pushes, never adds a remote and never writes inside the private repo.

Start (from the TWAI_Rome2 folder): python twai_dev\\tools\\twai_export.py [--out DIR] [--repo DIR] [--scan-only]
Default --out: the sibling folder "<repo folder name>_public" next to the repo folder.
Exit code: 0 ok, 1 privacy hits, 2 refused (bad target, folder without marker), 3 git error."""
import argparse
import fnmatch
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

# ---- what stays private (paths relative to the repo root, "/" separators) ----
EXCLUDE_DIRS = [
    "twai_dev/archive/",                 # old code, old handovers, backups
    "twai_dev/sitzungen/",               # game test session logs
    "_to_delete/",                       # cleanup trash
    "twai_mod/pack/",                    # pack copy (game mod data)
    "twai_mod/code/fatigue_probe_out/",  # memory dumps of the game process
    "twai_dev/tools/fatigue_probe_out/",  # same, since the probe moved to tools
    "twai_dev/data/twai_naval/",         # raw extracts from the game packs (tiles, height maps)
    "twai_dev/data/twai_packdump/",      # extracted game tables
    "twai_karten/",                      # extracted map data
    "twai_maps/",                        # map screenshots
]
EXCLUDE_FILES = [
    "twai_mod/config.json",              # local game path per PC
    "twai_mod/code/twai_units.json",     # unit data extracted from the game and DeI tables
    "twai_mod/code/twai_ammo.json",
    "twai_mod/code/twai_abilities.json",
    "twai_mod/code/twai_general_effects.json",
    "twai_mod/data/schema_rom2.ron",     # third party RPFM schema (license not checked)
]
EXCLUDE_GLOBS = [
    "*.pack", "*.dmp", "*.npz", "*.log", "*_log.txt.bak", "desktop.ini",
    "twai_units.json", "twai_units_*.json",          # not twai_unitsets.json (TWAI mod set table)
    "twai_mod/data/twai_abilities*.json", "twai_mod/data/twai_ammo*.json",
    "twai_mod/data/twai_general_effects*.json", "twai_mod/data/twai_ships*.json",
    "twai_mod/data/twai_*_auto_*.json", "twai_mod/data/twai_*_vanilla.json",
]
# Lines added to the exported .gitignore: the dropped data is rebuilt per PC and must not show up as new files.
GITIGNORE_ADD = ["twai_mod/config.json", "twai_mod/code/twai_units.json", "twai_mod/code/twai_ammo.json",
                 "twai_mod/code/twai_abilities.json", "twai_mod/code/twai_general_effects.json",
                 "twai_mod/code/fatigue_probe_out/", "twai_mod/data/*.json", "!twai_mod/data/twai_unitsets.json",
                 "!twai_mod/data/twai_map_box.json", "!twai_mod/data/twai_map_calib.json",
                 "twai_mod/data/schema_rom2.ron", "twai_dev/archive/", "twai_dev/data/"]

# ---- privacy scan ----
ALLOWED_MAILS = {"twai@localhost", "noreply@anthropic.com"}
ALLOWED_WORDS = {"bastion", "bastions"}            # game words that contain a user token
ALLOWED_USER_DIRS = {"public", "default", "all users", "<name>", "<user>", "%username%", "username", "user"}
# (file, rule) pairs that are known and generic: the desktop helper names the cloud sync folder that can move
# the desktop, without any personal part.
ALLOWED_HITS = {("twai_mod/start/twai_install_logo.py", "cloud")}
MIN_TOKEN = 4
CLOUD = "one" + "drive"                             # split so this file does not hit its own scan
MARKER = ".twai_export_marker"
MARKER_TEXT = "TWAI public export folder. Made by twai_dev/tools/twai_export.py; a new run replaces it.\n"
COMMIT_MSG = "TWAI: first public version"
NAME, MAIL = "TWAI", "twai@localhost"

RE_MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_SEP = r"(?:\\\\|\\|/)+"
RE_USERPATH = re.compile(r"(?:[A-Za-z]:|/[A-Za-z])" + _SEP + "users" + _SEP + r"([^\\/\s\"'`*?<>|:;,)\]]+)",
                         re.IGNORECASE)

README = """# TWAI: an AI field commander for Total War: Rome II (DeI)

TWAI commands the computer side in Rome II battles (field battles, sieges, settlements). A Lua bridge inside the
game writes the battle state once a second; Python reads it, decides and sends orders back. On the levels
"normal" and "hard", Claude (through Claude Code) makes the battle plan and reviews it during the battle.

## Requirements
- Windows, Total War: Rome II with the Divide et Impera (DeI) mod.
- Python 3 (with "Add Python to PATH").
- The TWAI pack (`TWAI_Claude_Rome2.pack`) in the game's `data` folder. It is not part of this repository.
- For levels 2 and 3: Claude Code with a paid Claude subscription. Level 1 runs on Python only.

## Quick start
1. Double click `1 Install TWAI.bat` (Python packages, pack check, map data, optional Claude Code login).
2. Build the unit data once: game and mod data are not in this repository. Run `twai_dev\\tools\\twai_packdump.bat`,
   then `twai_dev\\tools\\twai_units_build.bat <NAME>` (see the guide).
3. Double click `2 Start TWAI.bat`, choose a level and play.

Full guide: `GUIDE.md` (English) and `ANLEITUNG.md` (German). Development rules: `CLAUDE.md`.

## License
License: to be chosen by the owner.
"""


def rel_norm(p):
    return p.replace("\\", "/").lstrip("./") if p.startswith("./") else p.replace("\\", "/")


def excluded(rel):
    """True when the path (relative, "/" separators) is on the private list."""
    for d in EXCLUDE_DIRS:
        if rel == d.rstrip("/") or rel.startswith(d):
            return True
    if rel in EXCLUDE_FILES:
        return True
    base = rel.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(rel, g) or ("/" not in g and fnmatch.fnmatchcase(base, g)) for g in EXCLUDE_GLOBS)


def git(args, cwd, env=None, check=True):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, env=env)
    if check and r.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout


def identity_tokens(repo, extra=()):
    """Words that point to the owner or his PC: user name, PC name, non TWAI authors of the private history,
    the global git name. Read at run time, never written into a file."""
    toks = set()
    for v in (os.environ.get("USERNAME"), os.environ.get("USER"), os.environ.get("COMPUTERNAME"),
              os.path.basename(os.environ.get("USERPROFILE", "") or "")):
        if v:
            toks.add(v)
    try:
        out = git(["log", "--all", "--format=%an%n%cn%n%ae%n%ce"], repo).decode("utf-8", "replace")
        for line in out.splitlines():
            line = line.strip()
            if not line or line in (NAME, MAIL):
                continue
            if "@" in line:
                if line.lower() not in ALLOWED_MAILS:
                    toks.update((line, line.split("@", 1)[0]))
            else:
                toks.update(w for w in re.split(r"[\s._-]+", line))
    except RuntimeError:
        pass
    r = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True)
    gname = r.stdout.decode("utf-8", "replace").strip()
    if gname and gname != NAME:
        toks.update(re.split(r"[\s._-]+", gname))
    toks.update(extra)
    return sorted({t.lower() for t in toks if t and len(t) >= MIN_TOKEN and t.lower() not in ("twai", "localhost")})


def decode_text(data):
    """Text of a file or None for binary. Knows UTF-16 with BOM, UTF-8 and cp1252."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", "replace")
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def scan_text(rel, text, tokens):
    hits = []
    low = text.lower()
    for tok in tokens:
        start = 0
        while True:
            i = low.find(tok, start)
            if i < 0:
                break
            a, b = i, i + len(tok)
            while a > 0 and low[a - 1].isalpha():
                a -= 1
            while b < len(low) and low[b].isalpha():
                b += 1
            if low[a:b] not in ALLOWED_WORDS:
                hits.append((rel, "token", text[a:b][:60]))
            start = i + 1
    for m in RE_USERPATH.finditer(text):
        if m.group(1).lower() not in ALLOWED_USER_DIRS:
            hits.append((rel, "user path", m.group(0)[:80]))
    for m in RE_MAIL.finditer(text):
        if m.group(0).lower() not in ALLOWED_MAILS:
            hits.append((rel, "mail", m.group(0)))
    if CLOUD in low:
        hits.append((rel, "cloud", "cloud sync folder name"))
    return hits


def scan_tree(root, tokens):
    """Privacy hits [(rel path, rule, text)] over all files and file names below root (the marker and .git skipped)."""
    hits = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d != ".git"]
        for fn in fns:
            if fn == MARKER:
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            hits += [(rel, "file name", r[2]) for r in scan_text(rel, rel, tokens)]
            with open(full, "rb") as f:
                data = f.read()
            text = decode_text(data)
            if text is not None:
                hits += scan_text(rel, text, tokens)
            else:
                for tok in tokens:
                    if tok.encode("utf-8") in data.lower() or tok.encode("utf-16-le") in data.lower():
                        hits.append((rel, "token (binary)", tok))
    return [h for h in hits if (h[0], h[1]) not in ALLOWED_HITS]


def inside(child, parent):
    child, parent = os.path.normcase(os.path.realpath(child)), os.path.normcase(os.path.realpath(parent))
    return child == parent or child.startswith(parent.rstrip("\\/") + os.sep)


def _force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path):
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_force_remove)
    else:
        shutil.rmtree(path, onerror=_force_remove)


def check_target(out, repo):
    """None when out may be (re)written, else the reason for refusing."""
    if inside(out, repo):
        return "target is inside the private repo"
    if inside(repo, out):
        return "target contains the private repo"
    if os.path.exists(out):
        if not os.path.isdir(out):
            return "target exists and is not a folder"
        if os.listdir(out) and not os.path.isfile(os.path.join(out, MARKER)):
            return "target folder exists without the export marker (not made by this tool), left untouched"
    return None


def build_stage(repo, stage):
    """Unpack `git archive HEAD` into stage without the private paths. Returns (written rel paths, dropped)."""
    data = git(["archive", "--format=tar", "HEAD"], repo)
    written, dropped = [], []
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        for m in tf.getmembers():
            rel = rel_norm(m.name)
            if not m.isfile():
                continue
            if excluded(rel):
                dropped.append(rel)
                continue
            dest = os.path.join(stage, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with tf.extractfile(m) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            written.append(rel)
    if not any(r.lower() == "readme.md" for r in written):
        with open(os.path.join(stage, "README.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(README)
        written.append("README.md")
    gi = os.path.join(stage, ".gitignore")
    if os.path.isfile(gi):
        with open(gi, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n# GH1: data that is built per PC and is not part of the public repo\n")
            f.write("\n".join(GITIGNORE_ADD) + "\n")
    return written, dropped


def commit_export(out):
    env = dict(os.environ, GIT_AUTHOR_NAME=NAME, GIT_AUTHOR_EMAIL=MAIL, GIT_COMMITTER_NAME=NAME,
               GIT_COMMITTER_EMAIL=MAIL)
    git(["init", "-q", "-b", "main"], out)
    git(["config", "user.name", NAME], out)
    git(["config", "user.email", MAIL], out)
    git(["config", "core.autocrlf", "false"], out)
    with open(os.path.join(out, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
        f.write("\n" + MARKER + "\n")
    git(["add", "-A", "-f", "--", "."], out)
    git(["reset", "-q", "--", MARKER], out, check=False)
    git(["commit", "-q", "-m", COMMIT_MSG], out, env=env)
    return git(["ls-files"], out).decode("utf-8", "replace").splitlines()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the anonymous public TWAI repo locally (no push).")
    ap.add_argument("--repo", default=None, help="private repo (default: the repo of this tool)")
    ap.add_argument("--out", default=None, help="export folder (default: sibling <repo>_public)")
    ap.add_argument("--scan-only", action="store_true", help="build and scan in a temp folder, write nothing")
    ap.add_argument("--token", action="append", default=[], help="extra private word for the scan")
    a = ap.parse_args(argv)
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        repo = a.repo or git(["rev-parse", "--show-toplevel"], here).decode().strip()
        repo = os.path.realpath(repo)
    except RuntimeError as e:
        print("ERROR: " + str(e))
        return 3
    out = os.path.realpath(a.out or os.path.join(os.path.dirname(repo), os.path.basename(repo) + "_public"))
    if not a.scan_only:
        why = check_target(out, repo)
        if why:
            print("REFUSED: " + why + ": " + out)
            return 2
    tokens = identity_tokens(repo, a.token)
    stage = tempfile.mkdtemp(prefix="twai_export_")
    try:
        try:
            written, dropped = build_stage(repo, stage)
        except RuntimeError as e:
            print("ERROR: " + str(e))
            return 3
        hits = scan_tree(stage, tokens)
        print("files: %d kept, %d dropped by the private list" % (len(written), len(dropped)))
        print("privacy scan: %d words checked, %d hits" % (len(tokens), len(hits)))
        if hits:
            for rel, rule, txt in hits[:200]:
                print("HIT  %s  [%s]  %s" % (rel, rule, txt))
            print("RESULT: export FAILED, privacy hits (nothing written)")
            return 1
        if a.scan_only:
            print("RESULT: scan clean (scan only, nothing written)")
            return 0
        with open(os.path.join(stage, MARKER), "w", encoding="utf-8", newline="\n") as f:
            f.write(MARKER_TEXT)
        if os.path.exists(out):
            remove_tree(out)
        shutil.move(stage, out)
        stage = None
        try:
            tracked = commit_export(out)
        except RuntimeError as e:
            print("ERROR: " + str(e))
            return 3
        if len(tracked) != len(written):
            print("ERROR: %d files committed, %d written" % (len(tracked), len(written)))
            return 3
        size = sum(os.path.getsize(os.path.join(out, *r.split("/"))) for r in tracked)
        print("export: %s, %d files, %.1f MB, one commit by %s <%s>" % (out, len(tracked), size / 1e6, NAME, MAIL))
        print("RESULT: export done (local only, no remote, no push)")
        return 0
    finally:
        if stage and os.path.isdir(stage):
            remove_tree(stage)


if __name__ == "__main__":
    sys.exit(main())
