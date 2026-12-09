"""twai_release.py - REL1: builds the player ZIP of TWAI (and, with --source, the tree for a new public git repo).

Input: only the files tracked at git HEAD (`git archive HEAD`, never untracked or ignored files) plus the built pack
twai_mod\\pack\\TWAI_Claude_Rome2_new.pack (shipped as twai_mod\\pack\\TWAI_Claude_Rome2.pack). The pack is checked with
twai_packbuild.check_pack against the HEAD Lua sources and must not carry any scripting.lua.

Output (default folder _release at the repo root, ignored by git):
  TWAI_Rome2_<version>.zip   top folder TWAI_Rome2\\ with the two start buttons, GUIDE.md, NOTICE.md
                             (LICENSE too when tracked), README.md, README_de.md and docs\\public when tracked, twai_mod\\ (code,
                             data, start, config.json, requirements.txt, REQUIREMENTS.md, pack) plus the twai_dev\\tools
                             files the installer calls. PNG1: the mod manager picture twai_mod\\pack\\TWAI_Claude_Rome2.png
                             comes from git HEAD (a WARNING when HEAD has none, the zip is still written).
  public_repo\\               (--source) the player files without the pack and its picture, plus twai_dev\\tools, twai_dev\\tests,
                             docs\\public (when tracked), .gitignore, .gitattributes. No CLAUDE.md, no history, no repo.
UPD1: both outputs get twai_mod\\version.txt (one line, the version text). The update check of the start button
(twai_mod\\start\\twai_update.py) compares it with the newest GitHub release tag, so --version must equal the tag
without its leading "v" (tag v0.1.4 -> --version 0.1.4).
README.md, README_de.md and docs\\public come from their own package; this tool never writes them.
Before anything is written, every output file (and its name) is scanned as text and as bytes (UTF-8, cp1252, UTF-16):
private words, mail addresses, user folders, PC names, Steam ids, API keys. Any hit, a file over 50 MB or a pack with
scripting.lua aborts the run and nothing is written.
HOOK2 silence scan: every output file (names and bytes, the Lua inside the pack too, pictures and zips skipped) is
also scanned with the patterns of twai_dev\\tools\\twai_release_silence.txt (local, ignored by git). Any hit, or a
missing pattern file, aborts the run (exit 1) and nothing is written.

Private words: USERNAME, COMPUTERNAME, the user folder name and the global git name, read at run time, plus one word
per line from twai_dev\\tools\\twai_release_private.txt (local, ignored by git), the env TWAI_PRIVATE_WORDS (comma
separated) and --token. None of them is ever written into a tracked file.

REL2 (2026-11-29, owner: no values derived from the game or DeI are shipped): every path that
twai_derived.is_derived names (unit, ability, ammo, effects and ship json, building categories, the unit manifest,
state files, twai_karten, twai_maps, twai_packdump, the wall model zip, pack indexes) is left out; schema_rom2.ron
(RPFM schema) and twai_unitsets_template.json (pack names only) stay. Release check: a derived path in the file
lists or in the written zip aborts (exit 5, the zip is removed).

Start (from the TWAI_Rome2 folder):
  python twai_dev\\tools\\twai_release.py [--version V] [--out DIR] [--pack FILE] [--source] [--token WORD]
Exit code: 0 ok, 1 scan hits or size, 2 pack problem, 3 git or input error, 4 refused output folder,
5 derived data in the release."""
import argparse
import ast
import datetime
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
_CODE = os.path.join(os.path.dirname(os.path.dirname(TOOLS)), "twai_mod", "code")
if _CODE not in sys.path:
    sys.path.append(_CODE)
import twai_derived as DV   # noqa: E402  REL2: the one list of derived data names (never shipped)

TOP = "TWAI_Rome2"                                   # top folder inside the zip (the guides name this folder)
PACK_SRC = "twai_mod/pack/TWAI_Claude_Rome2_new.pack"
PACK_DEST = "twai_mod/pack/TWAI_Claude_Rome2.pack"
PNG_REL = "twai_mod/pack/TWAI_Claude_Rome2.png"     # PNG1: mod manager picture, taken from HEAD despite twai_mod/pack/
VERSION_REL = "twai_mod/version.txt"                # UPD1: one line, the --version text (zip and public tree)
MAX_BYTES = 50 * 1024 * 1024
MARKER = ".twai_release_marker"
PRIVATE_FILE = "twai_release_private.txt"           # next to this tool, ignored by git

PLAYER_ROOT = ["1 Install TWAI.bat", "2 Start TWAI.bat", "3 Uninstall TWAI.bat", "GUIDE.md", "README.md",
               "README_de.md", "NOTICE.md", "LICENSE", "LICENSE.md", "LICENSE.txt"]
PUBLIC_EXTRA_ROOT = [".gitignore", ".gitattributes"]
PUBLIC_DIRS = ["twai_dev/tools/", "twai_dev/tests/", "docs/public/"]   # README pages and docs/public: own package
EXCLUDE_PREFIXES = ["_to_delete/", "_release/", "twai_dev/archive/", "twai_dev/sessions/", "twai_dev/docs/",
                    "twai_dev/data/", "twai_mod/pack/", "twai_mod/code/fatigue_probe_out/", "twai_dev/tools/fatigue_probe_out/"]
EXCLUDE_NAMES = {"prof.out", "desktop.ini", "HANDOFF.md", "CLAUDE.md", "ANLEITUNG.md"}   # owner 09.12.: English only for players
EXCLUDE_EXT = (".pyc", ".pyo", ".dmp", ".npz", ".pack")
RE_SCRIPTING = re.compile(r"(^|/)scripting[^/]*\.lua$", re.I)      # the old DeI copy, never shipped

NOTICE_DRAFT = """# NOTICE

TWAI is an unofficial fan mod for Total War: Rome II, made to work with the Divide et Impera (DeI) mod.
It is not made, endorsed or supported by Creative Assembly, SEGA or the DeI team.
TWAI ships no game or DeI files and no values derived from them. You need your own copy of Total War: Rome II.
TWAI builds its unit data, maps and wall models on your PC from the game and mods you have installed.
"Total War" and "Rome II" are trademarks of their owners.

## Licence
MIT licence, see LICENSE. Anyone may use and change TWAI as long as the project is named.
"""

# ---- scan rules ----
ALLOWED_MAILS = {"noreply@anthropic.com", "twai@localhost"}
ALLOWED_WORDS = {"bastion", "bastions"}
ALLOWED_USER_DIRS = {"public", "user", "<user>", "<name>", "%username%", "username", "default", "all users"}
MIN_TOKEN = 4
RE_MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_SEP = r"(?:\\\\|\\|/)+"
RE_USERPATH = re.compile(r"(?:[A-Za-z]:|/[A-Za-z])" + _SEP + "users" + _SEP + r"([^\\/\s\"'`*?<>|:;,)\]]+)", re.I)
RE_PCNAME = re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{5,}\b")
RE_STEAM64 = re.compile(r"\b7656119\d{10}\b")
RE_USERDATA = re.compile(r"userdata" + _SEP + r"\d{3,}", re.I)
RE_DIGITDIR = re.compile(_SEP + r"(\d{8,})(?=\\|/)")
RE_WORKSHOP = re.compile(r"workshop" + _SEP + "content" + _SEP + r"\d+" + _SEP + "$", re.I)
RE_KEYS = [("anthropic key", re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")),
           ("github token", re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{20,}")),
           ("github token", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
           ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
           ("openai key", re.compile(r"\bsk-[A-Za-z0-9]{32,}"))]
SILENCE_FILE = "twai_release_silence.txt"           # HOOK2: next to this tool, ignored by git, one regex per line
SILENCE_SKIP_EXT = (".png", ".ico", ".zip")


# ---------------------------------------------------------------------------------------------------------------
# git input
def git(args, cwd):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout


def head_tree(repo):
    """{rel path: bytes} of every file tracked at HEAD (git archive of the committed bytes, no line end conversion,
    so the Lua sources equal the bytes twai_packbuild put into the pack)."""
    data = git(["-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar", "HEAD"], repo)
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        for m in tf.getmembers():
            if m.isfile():
                with tf.extractfile(m) as f:
                    out[m.name.replace("\\", "/")] = f.read()
    return out


def default_version(repo):
    try:
        stamp = git(["log", "-1", "--format=%cd", "--date=format:%Y%m%d"], repo).decode().strip()
        short = git(["rev-parse", "--short=7", "HEAD"], repo).decode().strip()
        return "%s-%s" % (stamp, short)
    except RuntimeError:
        return datetime.date.today().strftime("%Y%m%d")


# ---------------------------------------------------------------------------------------------------------------
# selection
def excluded(rel):
    if any(rel.startswith(p) for p in EXCLUDE_PREFIXES) or DV.is_derived(rel):   # REL2: no derived data
        return True
    base = rel.rsplit("/", 1)[-1]
    if base in EXCLUDE_NAMES or base.lower().endswith(EXCLUDE_EXT) or "/__pycache__/" in "/" + rel:
        return True
    return bool(RE_SCRIPTING.search(rel))


def _mod_index(tree, folder):
    return {r.rsplit("/", 1)[-1][:-3]: r for r in tree
            if r.startswith(folder) and r.endswith(".py") and "/" not in r[len(folder):]}


def _refs(src):
    """(imported module names, string constants without docstrings) of a Python source; empty on a syntax error."""
    try:
        t = ast.parse(src)
    except SyntaxError:
        return set(), set()
    mods, strs = set(), set()
    doc = {id(n.value) for n in ast.walk(t) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    for n in ast.walk(t):
        if isinstance(n, ast.Import):
            mods.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            mods.add(n.module.split(".")[0])
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc:   # no docstrings
            strs.add(n.value)
    return mods, strs


def reachable(tree):
    """BFS over imports and "x.py" strings from the start scripts and the commander entry points.
    Returns (set of reachable .py rel paths, all string constants of them, joined source text)."""
    code, start, tools = (_mod_index(tree, "twai_mod/code/"), _mod_index(tree, "twai_mod/start/"),
                          _mod_index(tree, "twai_dev/tools/"))
    by_name = {}
    for idx in (tools, start, code):                 # code wins over tools, start over tools
        by_name.update(idx)
    todo = list(start.values())
    for name in ("twai_general2", "twai_exec"):
        if name in code:
            todo.append(code[name])
    for rel, data in tree.items():                   # .py names the PowerShell and batch starters call
        if rel.startswith("twai_mod/start/") and rel.endswith(".ps1") or rel in PLAYER_ROOT and rel.endswith(".bat"):
            for nm in re.findall(r"([A-Za-z0-9_]+)\.py", data.decode("utf-8", "replace")):
                if nm in by_name:
                    todo.append(by_name[nm])
    seen, strs, text = set(), set(), []
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        seen.add(rel)
        src = tree[rel].decode("utf-8", "replace")
        text.append(src)
        mods, s = _refs(src)
        strs |= s
        for m in mods:
            if m in by_name:
                todo.append(by_name[m])
        for v in s:
            for nm in re.findall(r"([A-Za-z0-9_]+)\.py\b", v):
                if nm in by_name:
                    todo.append(by_name[nm])
    return seen, strs, "\n".join(text)


def referenced(base, strs, text):
    """True when a data file name appears in the reachable code (also as a variant prefix like twai_ships_)."""
    if base in text:
        return True
    stem = base.rsplit(".", 1)[0]
    pre = re.match(r"(twai_[a-z0-9]+_)", stem)
    return bool(pre and pre.group(1) in text) or any(stem == s for s in strs)


def select(tree):
    """(player files {rel: bytes}, public files {rel: bytes}, report dict)."""
    reach, strs, text = reachable(tree)
    tool_reach = {r for r in reach if r.startswith("twai_dev/tools/")}
    for rel in tree:                                  # batch files the reachable code names (twai_mapdump.bat)
        if rel.startswith("twai_dev/tools/") and rel.endswith(".bat") and any(rel.rsplit("/", 1)[-1] in v for v in strs):
            tool_reach.add(rel)
    player, dropped = {}, []
    for rel, data in tree.items():
        keep = (rel in PLAYER_ROOT or rel.startswith("twai_mod/") or rel in tool_reach
                or rel.startswith("docs/public/"))   # the README pages link to docs/public
        if keep and not excluded(rel):
            player[rel] = data
        else:
            dropped.append(rel)
    public = {r: d for r, d in player.items()}
    for rel, data in tree.items():
        if (rel in PUBLIC_EXTRA_ROOT or any(rel.startswith(d) for d in PUBLIC_DIRS)) \
                and not excluded(rel):
            public[rel] = data
    unused_py = sorted(r for r in player if r.endswith(".py") and r not in reach)
    unused_data = sorted(r for r in player if (r.startswith("twai_mod/code/") or r.startswith("twai_mod/data/"))
                         and not r.endswith(".py") and not referenced(r.rsplit("/", 1)[-1], strs, text))
    game_data = sorted((r, len(d)) for r, d in player.items() if r.startswith("twai_mod/data/")
                       or re.search(r"twai_mod/code/twai_[^/]*\.json$", r))   # REL2: kept data files (none derived)
    big_drops = sorted(r for r in dropped if "/" not in r)
    rep = {"tools": sorted(tool_reach), "unused_py": unused_py, "unused_data": unused_data, "game_data": game_data,
           "dropped_count": len(dropped), "dropped_top": big_drops,
           "dropped_dev": sorted({"/".join(r.split("/")[:2]) + "/" for r in dropped if r.startswith("twai_dev/")}),
           "derived": sorted(r for r in dropped if DV.is_derived(r)),
           "dropped_mod": sorted(r for r in dropped if r.startswith("twai_mod/") and not DV.is_derived(r))}
    return player, public, rep


def derived_in(files):
    """REL2: paths of derived game or mod data among files (the release check: must be empty)."""
    return sorted(r for r in files if DV.is_derived(r))


def zip_derived(path):
    """REL2: derived data entries of a written zip (names below the top folder)."""
    with zipfile.ZipFile(path) as z:
        return sorted(n for n in z.namelist() if DV.is_derived(n.split("/", 1)[1] if n.startswith(TOP + "/") else n))


# ---------------------------------------------------------------------------------------------------------------
# privacy and safety scan
def private_tokens(extra=()):
    toks = set(extra)
    for v in (os.environ.get("USERNAME"), os.environ.get("USER"), os.environ.get("COMPUTERNAME"),
              os.path.basename(os.environ.get("USERPROFILE", "") or "")):
        if v:
            toks.add(v)
    toks.update(w for w in (os.environ.get("TWAI_PRIVATE_WORDS") or "").split(","))
    pf = os.path.join(TOOLS, PRIVATE_FILE)
    if os.path.isfile(pf):
        with open(pf, encoding="utf-8") as f:
            toks.update(line.strip() for line in f if line.strip() and not line.startswith("#"))
    try:
        r = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, timeout=30)
        toks.update(re.split(r"[\s._-]+", r.stdout.decode("utf-8", "replace").strip()))
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted({t.strip().lower() for t in toks if t and len(t.strip()) >= MIN_TOKEN
                   and t.strip().lower() not in ("twai", "localhost", "user", "users", "public")})


def text_views(data):
    """Every text reading of a file: UTF-8 / UTF-16 by BOM or cp1252, and for binary data also latin-1 and both
    UTF-16 alignments, so a name hidden in a binary or a UTF-16 file is found too."""
    views = []
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        views.append(data.decode("utf-16", "replace"))
    else:
        try:
            views.append(data.decode("utf-8"))
        except UnicodeDecodeError:
            views.append(data.decode("cp1252", "replace"))
    if b"\x00" in data:
        views.append(data.decode("latin-1"))
        views.append(data.decode("utf-16-le", "replace"))
        views.append(data[1:].decode("utf-16-le", "replace"))
    return views


def scan_text(rel, text, tokens):
    hits = []
    low = text.lower()
    for tok in tokens:
        i = low.find(tok)
        while i >= 0:
            a, b = i, i + len(tok)
            while a > 0 and low[a - 1].isalpha():
                a -= 1
            while b < len(low) and low[b].isalpha():
                b += 1
            if low[a:b] not in ALLOWED_WORDS:
                hits.append((rel, "private word", text[a:b][:40]))
            i = low.find(tok, i + 1)
    for m in RE_USERPATH.finditer(text):
        if m.group(1).lower() not in ALLOWED_USER_DIRS:
            hits.append((rel, "user path", m.group(0)[:80]))
    for m in RE_MAIL.finditer(text):
        if m.group(0).lower() not in ALLOWED_MAILS:
            hits.append((rel, "mail", m.group(0)[:80]))
    for m in RE_PCNAME.finditer(text):
        hits.append((rel, "pc name", m.group(0)))
    for rx, what in ((RE_STEAM64, "steam id"), (RE_USERDATA, "steam userdata id")):
        for m in rx.finditer(text):
            hits.append((rel, what, m.group(0)))
    for m in RE_DIGITDIR.finditer(text):
        if not RE_WORKSHOP.search(text[max(0, m.start() - 60):m.start() + 1]):
            hits.append((rel, "long id in a path", text[max(0, m.start() - 30):m.end()][-60:]))
    for what, rx in RE_KEYS:
        for m in rx.finditer(text):
            hits.append((rel, what, m.group(0)[:12] + "..."))
    return hits


def load_silence(path=None):
    """HOOK2: compiled pattern from the local pattern file (one regex per line, # lines and empty lines skipped),
    None when the file is missing or holds no pattern."""
    path = path or os.path.join(TOOLS, SILENCE_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            parts = [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        return None
    return re.compile("|".join(parts), re.I) if parts else None


def silence_hits(tree, rx):
    """HOOK2: [(rel, snippet)] for the pattern rx over the names and bytes of {rel: bytes}. The pack is scanned as text
    (its Lua is plain); .png, .ico and .zip are skipped. Bytes are read as UTF-8 and latin-1, errors ignored."""
    hits = []
    for rel, data in sorted(tree.items()):
        found = set()
        texts = [rel]
        if not rel.lower().endswith(SILENCE_SKIP_EXT):
            texts += [data.decode("utf-8", "ignore"), data.decode("latin-1", "ignore")]
        for text in texts:
            for m in rx.finditer(text):
                snip = " ".join(text[max(0, m.start() - 30):m.end() + 30].split())[:80]
                if snip not in found:
                    found.add(snip)
                    hits.append((rel, snip))
    return hits


def scan_files(files, tokens):
    """Hits [(rel, rule, text)] over the names and bytes of {rel: bytes}; also files over MAX_BYTES."""
    hits = []
    for rel, data in sorted(files.items()):
        hits += [(rel, "file name: " + h[1], h[2]) for h in scan_text(rel, rel, tokens)]
        if len(data) > MAX_BYTES:
            hits.append((rel, "size", "%.1f MB > %d MB" % (len(data) / 1e6, MAX_BYTES // (1024 * 1024))))
        seen = set()
        for view in text_views(data):
            for h in scan_text(rel, view, tokens):
                if h not in seen:
                    seen.add(h)
                    hits.append(h)
    return hits


# ---------------------------------------------------------------------------------------------------------------
# pack
def _pack_eol(pack_path, rel, data):
    """Fix 02.12.: twai_packbuild packs the working tree files, whose line ends depend on core.autocrlf (CRLF on the
    owner PC, the pack mixes CRLF and LF), while HEAD holds LF. When the pack entry of this Lua file equals the HEAD
    bytes after CRLF -> LF, the pack's bytes are returned (same content), else the HEAD bytes (check_pack reports it)."""
    import twai_packbuild as PB
    name = rel.rsplit("/", 1)[-1]
    try:
        _t, ents = PB.read_pack(pack_path)
    except Exception:   # noqa: BLE001
        return data
    for n, d in ents:
        if n.replace("\\", "/").rsplit("/", 1)[-1] == name and d != data and \
                d.replace(b"\r\n", b"\n") == data.replace(b"\r\n", b"\n"):
            return d
    return data


def check_pack_file(pack_path, code_dir):
    """Problem rows of the pack: twai_packbuild.check_pack against the HEAD Lua sources, plus no scripting.lua."""
    import twai_packbuild as PB
    try:
        _t, ents = PB.read_pack(pack_path)
    except Exception as e:   # noqa: BLE001
        return ["pack not readable: %s" % e]
    rows = ["pack carries %s" % n for n, _d in ents if "scripting" in n.lower() and n.lower().endswith(".lua")]
    rows += PB.check_pack(pack_path, code=code_dir)
    return rows


# ---------------------------------------------------------------------------------------------------------------
# output
def _force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path):
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_force_remove)
    else:
        shutil.rmtree(path, onerror=_force_remove)


def crlf(rel, data):
    """Windows start files (.bat, .cmd, .ps1) get CRLF line ends in the zip: cmd.exe mis-reads labels in LF files."""
    if rel.lower().endswith((".bat", ".cmd", ".ps1")) and b"\x00" not in data:
        return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return data


def write_zip(path, files):
    tmp = path + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(files):
            z.writestr(TOP + "/" + rel, crlf(rel, files[rel]))
    os.replace(tmp, path)


def write_tree(folder, files):
    if os.path.exists(folder):
        if os.listdir(folder) and not os.path.isfile(os.path.join(folder, MARKER)):
            return "folder exists without the release marker, left untouched: " + folder
        remove_tree(folder)
    for rel, data in files.items():
        dest = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
    with open(os.path.join(folder, MARKER), "w", encoding="utf-8", newline="\n") as f:
        f.write("Made by twai_dev/tools/twai_release.py (REL1); a new run with --source replaces this folder.\n")
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the TWAI player ZIP (REL1). Nothing goes online.")
    ap.add_argument("--repo", default=None, help="repo root (default: the repo of this tool)")
    ap.add_argument("--out", default=None, help="output folder (default: <repo>/_release)")
    ap.add_argument("--version", default=None, help="version text in the zip name (default: <commit date>-<hash>)")
    ap.add_argument("--pack", default=None, help="built pack (default: <repo>/" + PACK_SRC + ")")
    ap.add_argument("--source", action="store_true", help="also write <out>/public_repo")
    ap.add_argument("--token", action="append", default=[], help="extra private word for the scan")
    a = ap.parse_args(argv)
    try:
        repo = os.path.realpath(a.repo or git(["rev-parse", "--show-toplevel"], TOOLS).decode().strip())
        tree = head_tree(repo)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        print("ERROR: " + str(e))
        return 3
    version = a.version or default_version(repo)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}", version):
        print("ERROR: version must be letters, digits, dot, dash or underscore: %r" % version)
        return 3
    out = os.path.realpath(a.out or os.path.join(repo, "_release"))
    pack = os.path.realpath(a.pack or os.path.join(repo, *PACK_SRC.split("/")))
    if not os.path.isfile(pack):
        print("ERROR: pack missing: %s (build it with twai_dev\\tools\\twai_packbuild.py)" % pack)
        return 3
    player, public, rep = select(tree)
    notes = []
    if not any(r in player for r in ("NOTICE.md", "LICENSE", "LICENSE.md", "LICENSE.txt")):
        player["NOTICE.md"] = public["NOTICE.md"] = NOTICE_DRAFT.encode("utf-8")
        notes.append("NOTICE.md not tracked: the built-in draft was added")
    for page in ("README.md", "README_de.md"):
        if page not in player:
            notes.append(page + " not tracked at HEAD: not in this release (written by its own package)")
    # the pack is checked against the HEAD Lua sources (written to a temp folder), never the working tree
    stage = tempfile.mkdtemp(prefix="twai_rel1_")
    try:
        code_dir = os.path.join(stage, "code")
        os.makedirs(code_dir)
        for rel, data in tree.items():
            if rel.startswith("twai_mod/code/") and rel.endswith(".lua") and rel.count("/") == 2:
                data = _pack_eol(pack, rel, data)   # fix 02.12.: line ends as in the pack, the content must match
                with open(os.path.join(code_dir, rel.rsplit("/", 1)[-1]), "wb") as f:
                    f.write(data)
        prows = check_pack_file(pack, code_dir)
    finally:
        remove_tree(stage)
    if prows:
        for r in prows:
            print("PACK PROBLEM " + r)
        print("RESULT: release FAILED, pack problems (nothing written)")
        return 2
    with open(pack, "rb") as f:
        player[PACK_DEST] = f.read()
    if PNG_REL in tree:   # PNG1: explicit exception to EXCLUDE_PREFIXES, player zip only, scanned like every file
        player[PNG_REL] = tree[PNG_REL]
    else:
        print("WARNING: %s is not tracked at HEAD: the zip has no mod manager picture" % PNG_REL)
    player[VERSION_REL] = public[VERSION_REL] = (version + "\n").encode("ascii")   # UPD1: read by twai_update.py
    tokens = private_tokens(a.token)
    zip_name = "TWAI_Rome2_%s.zip" % version
    hits = scan_files(player, tokens) + [h for h in scan_files(public, tokens) if h[0] not in player]
    hits += [("(zip name)", "file name: " + h[1], h[2]) for h in scan_text(zip_name, zip_name, tokens)]
    print("version %s: %d player files, %d public repo files, %d tracked files left out" %
          (version, len(player), len(public), rep["dropped_count"]))
    print("scan: %d private words, %d hits" % (len(tokens), len(hits)))
    if hits:
        for rel, rule, txt in hits[:200]:
            print("HIT  %s  [%s]  %s" % (rel, rule, txt))
        print("RESULT: release FAILED, scan hits (nothing written)")
        return 1
    srx = load_silence()   # HOOK2
    if srx is None:
        print("RESULT: release FAILED, the local pattern file %s is missing (nothing written)" % SILENCE_FILE)
        return 1
    quiet = silence_hits(player, srx) + [h for h in silence_hits(public, srx) if h[0] not in player]
    print("silence scan: %d hits" % len(quiet))
    if quiet:
        for rel, txt in quiet[:200]:
            print("SILENCE  %s  %s" % (rel, txt))
        print("RESULT: release FAILED, silence scan hits (nothing written)")
        return 1
    bad = derived_in(player) + [r for r in derived_in(public) if r not in player]   # REL2 release check
    if bad:
        for r in bad[:200]:
            print("DERIVED  %s" % r)
        print("RESULT: release FAILED, derived game or mod data in the release (nothing written)")
        return 5
    os.makedirs(out, exist_ok=True)
    zpath = os.path.join(out, zip_name)
    write_zip(zpath, player)
    zbad = zip_derived(zpath)   # REL2: the written zip once more
    if zbad:
        os.remove(zpath)
        for r in zbad[:200]:
            print("DERIVED  %s (in the zip)" % r)
        print("RESULT: release FAILED, derived data in the written zip (zip removed)")
        return 5
    if a.source:
        why = write_tree(os.path.join(out, "public_repo"), public)
        if why:
            print("REFUSED: " + why)
            return 4
    for n in notes:
        print("NOTE " + n)
    print("tools for the installer: " + ", ".join(rep["tools"]))
    print("data files kept (TWAI's own or third party, no derived values): %d files, %.1f MB" % (
        len(rep["game_data"]), sum(s for _r, s in rep["game_data"]) / 1e6))
    for r, s in rep["game_data"]:
        print("  DATA %-52s %9d B" % (r, s))
    print("derived data left out (built on the player's PC): %d tracked files" % len(rep["derived"]))
    for r in rep["derived"]:
        print("  DERIVED (left out) " + r)
    for r in rep["unused_py"]:
        print("  UNREACHED module (kept) " + r)
    for r in rep["unused_data"]:
        print("  UNREFERENCED file (kept) " + r)
    print("left out: root %s; twai_mod %s; dev %s" % (rep["dropped_top"], rep["dropped_mod"] or "-",
                                                        rep["dropped_dev"]))
    print("zip: %s, %.2f MB, %d files" % (zpath, os.path.getsize(zpath) / 1e6, len(player)))
    if a.source:
        print("public repo tree: %s (%d files, no git history)" % (os.path.join(out, "public_repo"), len(public)))
    print("RESULT: release done (local only, nothing uploaded)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
