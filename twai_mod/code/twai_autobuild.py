# -*- coding: utf-8 -*-
"""twai_autobuild.py - AB1 (2026-11-18): unit data for a new or updated battle mod, built by TWAI itself.

twai_general2.load_units() calls check() at the start and before every battle. check() compares a fingerprint of the
mod packs in used_mods.txt (name, size, mtime) with the state file twai_autobuild_state.json in the data folder.
Nothing changed and the chosen set is exact: return at once (a few file stats, no work). Otherwise it dumps only the
packs that are new to the dump folder or whose fingerprint changed (twai_packdump.dump_packs), updates the manifest's
battle_pack_universe and dumped, and builds the unit data (twai_units_build.py in a subprocess, so the commander's
tick never waits):
  - the active battle packs have no set: a new set auto_<8 hex of the sorted battle pack names>,
  - a battle pack of an existing set changed: that set again under its own name (the reference set first).
A pack is a battle pack if its dump holds one of twai_units_build.BATTLE_TABLES (battle_packs_of_dump). Load order
priority stays with twai_dbmerge.DB / twai_units_build. Dump and build run in one daemon thread, one job at a time.
Until it is done the battle plays with the nearest set; the next load_units() picks the new set by itself.
Errors never reach the commander: log line "Unit data: auto build failed: <reason>" and diag E603; the same mod
fingerprint is not tried again in this process (next game start tries once more).
DB1 (2026-11-21): a pack folder in the dump without any file (the dump is git-ignored: a copy brought the folders
without the tables) is a lost dump and is dumped again, the game packs too; a changed game pack (update) is dumped
again and rebuilds every set. Guards: a set whose packs are neither in the dump nor on this PC is not built, and a
rebuilt table with fewer than SHRINK_MIN of the old entries puts the old files of the set back (log line
"Unit data: auto build WARNING: ...").
REL2 (2026-11-29): the release ships no unit data. The data-free template twai_unitsets_template.json (code folder,
pack names only) adds its set definitions to the planning: active battle packs that match a template set get that
name (DeI alone = set dei), and when the reference set (dei) has no units file yet but all its battle packs are in
used_mods.txt, it is built first from the player's packs, so every other set gets scale maps; a set already built
without maps is built again then. A PC without the reference packs keeps the raw values (no maps, documented in
twai_unitset.add_ref_values). status() and install_build() serve the installer and the start script.
"""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time

import twai_derived as D   # REL2: manifest template (pack names only)
import twai_paths as P
import twai_unitset as US

AUTOBUILD_ON = True   # AB1 switch: False = unit data only by hand (twai_packdump.bat, twai_units_build.bat)

STATE = "twai_autobuild_state.json"
BUILD_LOG = "twai_autobuild_log.txt"
BASE_PACKS = ("data.pack", "local_en.pack")   # same as twai_units_build.BASE_PACKS: fallback when <game>\data is unreadable
TEXT_PACK = "local_en.pack"   # PACK2 fix: the texts, always the last game pack
GAME_PACK_TYPES = (1, 2)      # PACK2 fix: pack header type 1 release, 2 patch (the game's own packs)
BUILD_TIMEOUT_S = 1800
SHRINK_MIN = 0.5   # DB1: a rebuilt table with fewer entries than this share of the old file keeps the old set
VANILLA_SET = "vanilla"   # Z30: name of the set built without battle mods (the game packs of base_packs)
CODE =os.path.dirname(os.path.abspath(__file__))

_LOCK = threading.Lock()
_JOB = {"thread": None, "last": None}
_FAILED = set()   # fingerprints whose job failed in this process


def config(game, here=None, cfg=None):
    """Paths of the job. cfg overrides single entries (tests)."""
    here = here or CODE
    game = P.game_root(game)   # XDIR1: exchange folder -> game folder
    twai = os.path.dirname(os.path.dirname(os.path.abspath(here)))   # twai_mod/code -> twai
    dev_dump = os.path.join(twai, "twai_dev", "data", "twai_packdump")
    c = {"code": here, "out": os.path.dirname(P.data_path(game, US.MANIFEST)),
         "dump": dev_dump if os.path.isdir(dev_dump) else P.data_path(game, "twai_packdump", write=True),
         "workshop": os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(game))), "workshop", "content",
                                  "214950"),
         "ammo": os.path.join(here, "twai_ammo.json"), "used_mods": P.used_mods_path(game)}   # ATT64
    c["schema"] = next((p for p in (P.data_path(game, "schema_rom2.ron"),
                                    os.path.join(os.path.dirname(here), "data", "schema_rom2.ron"),
                                    os.path.join(twai, "twai_dev", "data", "schema_rom2.ron")) if os.path.isfile(p)),
                       None)
    c.update(cfg or {})
    if "base" not in c:   # PACK2 fix: the game packs in the game's priority order (data_rome2.pack first)
        c["base"] = base_packs(game)
    c.setdefault("state", os.path.join(c["out"], STATE))
    c.setdefault("log", os.path.join(c["out"], BUILD_LOG))
    return c


def _pack_type(path):
    """Pack header type (1 release, 2 patch, 3 mod, 4 movie); -1 unreadable. Reads 8 bytes."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
        return int.from_bytes(head[4:8], "little") & 0x0F if head[:3] == b"PFH" and len(head) == 8 else -1
    except OSError:
        return -1


def base_packs(game):
    """PACK2 fix 08.12.: the game's own packs for the unit data, highest priority first: every data*.pack of
    <game>\\data whose header says patch or release, patch before release, then by name (data_rome2.pack before
    data.pack: on the beta update data.pack holds no db tables; DLC data_*.pack too), then local_en.pack for the texts.
    Only 8 header bytes per pack are read. BASE_PACKS when the data folder holds no such pack."""
    d = os.path.join(P.game_root(game) or "", "data")
    try:
        names = os.listdir(d)
    except OSError:
        return list(BASE_PACKS)
    out = []
    for n in names:
        low = n.lower()
        if low.startswith("data") and low.endswith(".pack"):
            t = _pack_type(os.path.join(d, n))
            if t in GAME_PACK_TYPES:
                out.append((-t, low, n))
    if not out:
        return list(BASE_PACKS)
    return [n for _t, _l, n in sorted(out)] + [TEXT_PACK]


def is_game_pack(name, base=()):
    """PACK2 fix: a pack of the game itself (in base, i.e. release or patch type in <game>\\data, in BASE_PACKS or
    data_rome2.pack), never a battle mod (mod packs have type 3 and are never in base)."""
    return (name or "").lower() in {b.lower() for b in tuple(base) + BASE_PACKS + ("data_rome2.pack",)}


def with_base(packs, base):
    """PACK2 fix: a stored pack list (set or template) with its game packs replaced by the current base list."""
    return [p for p in packs if not is_game_pack(p, base)] + list(base)


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path, obj):
    """Temp file + os.replace (never half written)."""
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def working_dirs(used_mods_path):
    """add_working_directory "<dir>" lines of used_mods.txt (workshop folders)."""
    import re
    try:
        with open(used_mods_path, "r", encoding="utf-8", errors="replace") as f:
            return re.findall(r'add_working_directory\s+"([^"]+)"', f.read())
    except OSError:
        return []


def resolve(game, name, wdirs, workshop):
    """(where, path) of a pack: <game>/data first, then the working directories, then the workshop folders."""
    p = os.path.join(P.game_root(game), "data", name)   # XDIR1
    if os.path.isfile(p):
        return ("data", p)
    for d in wdirs:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return ("workshop/" + os.path.basename(os.path.normpath(d)), p)
    if workshop and os.path.isdir(workshop):
        for d in sorted(os.listdir(workshop)):
            p = os.path.join(workshop, d, name)
            if os.path.isfile(p):
                return ("workshop/" + d, p)
    return None


def fingerprint(game, mods, c):
    """[[name, size, mtime]] in load order (size/mtime None for a pack not found) and {name: (where, path)}."""
    wdirs = working_dirs(c["used_mods"])
    fp, locs = [], {}
    for m in list(mods) + list(c.get("base") or BASE_PACKS):   # PACK2 fix: all game packs (data_rome2.pack too)
        loc = resolve(game, m, wdirs, c["workshop"])
        if loc:
            locs[m] = loc
            st = os.stat(loc[1])
            fp.append([m, st.st_size, int(st.st_mtime)])
        else:
            fp.append([m, None, None])
    return fp, locs


def has_files(d):
    """DB1: the folder tree d holds at least one file (stops at the first one)."""
    stack = [d]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    if e.is_file():
                        return True
                    if e.is_dir():
                        stack.append(e.path)
        except OSError:
            pass
    return False


def _records(dump):
    """{lower-case pack name: record} of the dump's _bericht.json."""
    rep = _read_json(os.path.join(dump, "_bericht.json")) or {}
    return {r["pack"].lower(): r for r in rep.get("packs", []) if r.get("pack")}


def _pack_dumped(dump, name, recs):
    """DB1: the dump really holds the pack: its folder holds a file, or it has no folder and its record says the dump
    took no file from it (no tables, skipped or unreadable). An empty pack folder, or a record with files taken but no
    folder, is a lost dump."""
    p = os.path.join(dump, name)
    if os.path.isdir(p):
        return has_files(p)
    r = recs.get(name.lower())
    return r is not None and not r.get("taken")


def dumped_in_folder(dump):
    """Lower-case names of the packs the dump folder really holds (folders with files and _bericht.json records)."""
    recs = _records(dump)
    names = [n for n in os.listdir(dump) if os.path.isdir(os.path.join(dump, n))] if os.path.isdir(dump) else []
    names = {n.lower(): n for n in names + [r["pack"] for r in recs.values()]}
    return {low for low, n in names.items() if _pack_dumped(dump, n, recs)}


def lost_dumps(dump, names):
    """DB1: packs among names that the dump knows (a folder or a record) but does not really hold."""
    recs = _records(dump)
    return [n for n in names if (os.path.isdir(os.path.join(dump, n)) or n.lower() in recs)
            and not _pack_dumped(dump, n, recs)]


def table_counts(out, files):
    """DB1: {table: entries} of a set's files ({kind: file name} of the manifest); missing files count nothing."""
    cnt = {}
    for kind, f in sorted((files or {}).items()):
        obj = _read_json(os.path.join(out, f)) if f else None
        if not isinstance(obj, dict):
            continue
        if kind == "ships":
            cnt["ships"] = len(obj.get("ships") or {})
        elif kind == "general_effects":
            for t in ("skills", "traits", "ancillaries"):
                cnt["general_effects." + t] = len(obj.get(t) or {})
        elif kind == "ammo":
            cnt["ammo.proj"] = len(obj.get("proj") or {})
        else:
            cnt[kind] = len(obj)
    return cnt


def shrunk_tables(old, new, ratio=None):
    """DB1: [(table, new count, old count)] of the tables whose rebuilt count is under ratio of the old count."""
    ratio = SHRINK_MIN if ratio is None else ratio
    return [(t, new.get(t, 0), n) for t, n in sorted(old.items()) if n and new.get(t, 0) < ratio * n]


def has_units(man, name, out):
    """The set's units file is there (twai_units_*.json are not in git: a set of the manifest may lack its data)."""
    f = (((man.get("sets") or {}).get(name) or {}).get("files") or {}).get("units")
    return bool(f) and os.path.isfile(os.path.join(out, f))


def has_deployables(man, name, out):
    """ATTFIX1: the set's deployables file is there, or the game does not use one (twai_deployables.PER_SET)."""
    import twai_deployables as DPL
    if not DPL.PER_SET:
        return True
    f = (((man.get("sets") or {}).get(name) or {}).get("files") or {}).get("deployables")
    return bool(f) and os.path.isfile(os.path.join(out, f))


def auto_name(active):
    if not active:
        return VANILLA_SET   # Z30: no battle mods = Rome 2 as it is
    return "auto_" + hashlib.sha1("\n".join(sorted(x.lower() for x in active)).encode("utf-8")).hexdigest()[:8]


def busy():
    t = _JOB.get("thread")
    return bool(t and t.is_alive())


def wait(timeout=None):
    """Tests: wait for the running job."""
    t = _JOB.get("thread")
    if t:
        t.join(timeout)
    return _JOB.get("last")


def _fail(log, diag, key, reason):
    if key:
        _FAILED.add(key)
    msg = "Unit data: auto build failed: %s" % reason
    try:
        log(msg)
    except Exception:  # noqa
        pass
    try:
        if diag is not None:
            diag.warn("E603", reason)
    except Exception:  # noqa
        pass


def check(game, here=None, ch=None, log=print, diag=None, cfg=None, dry=False):
    """Fast check at every load_units(). Returns {'status': ...}; never raises. dry: plan only, writes nothing."""
    if not AUTOBUILD_ON:
        return {"status": "off"}
    try:
        return _check(game, here, ch, log, diag, cfg, dry)
    except Exception as e:  # noqa
        if not dry:
            _fail(log, diag, None, "check: %s: %s" % (type(e).__name__, e))
        return {"status": "error", "error": str(e)}


def _check(game, here, ch, log, diag, cfg, dry):
    if busy():
        return {"status": "running"}
    c = config(game, here, cfg)
    mods = US.read_used_mods(game)
    if mods is None:
        return {"status": "no used_mods"}
    fp, locs = fingerprint(game, mods, c)
    key = json.dumps(fp)
    if key in _FAILED:
        return {"status": "failed earlier"}
    st = _read_json(c["state"])
    if ch is None:
        ch = US.choose(game, here)
    man = _read_json(os.path.join(c["out"], US.MANIFEST)) or {}
    exact = bool(ch.get("exact")) and has_units(man, ch.get("set"), c["out"]) and has_deployables(man, ch.get("set"), c["out"])   # ATTFIX1
    dirty = list((st or {}).get("dirty") or [])
    lost = {n.lower() for n in lost_dumps(c["dump"], list(locs))}   # DB1: empty pack folders in the dump
    if st and st.get("fp") == fp and exact and not dirty and not lost:
        return {"status": "ok"}
    in_folder = dumped_in_folder(c["dump"])
    known = in_folder | {x.lower() for x in man.get("dumped", [])}
    prev = {n.lower(): [s, t] for n, s, t in ((st or {}).get("fp") or [])}
    prev.update({k.lower(): v for k, v in ((st or {}).get("dumps") or {}).items()})
    to_dump, changed = [], []
    for n, s, t in fp:
        low, old = n.lower(), prev.get(n.lower())
        if n not in locs:
            continue   # missing packs cannot be dumped
        if low in lost or (old is not None and old != [s, t]):
            changed.append(low)   # DB1: a lost dump or a changed pack, the game packs too (game update)
            to_dump.append(n)
        elif is_game_pack(n, c.get("base") or ()):
            if st and st.get("fp") and old is None:   # PACK2 fix: a game pack new to the last build (data_rome2.pack,
                changed.append(low)                    # a DLC): dump it and rebuild every set once
                to_dump.append(n)
            continue   # the game packs otherwise only when a build needs them (_job)
        elif low not in known and old is None:
            to_dump.append(n)   # new to this PC
    dirty = sorted(set(dirty) | set(changed))
    if exact and not to_dump and not dirty:
        # nothing new: the dump and the sets fit the mods (first run: only remember the fingerprint)
        if not dry:
            _save_state(c, fp, (st or {}).get("dumps"), [], ch.get("set"), in_folder)
        return {"status": "state", "dump": [], "set": ch.get("set")}
    plan = {"status": "build", "dump": to_dump, "dirty": dirty, "exact": exact, "set": ch.get("set")}
    if dry:
        return plan
    if not c.get("schema"):
        _fail(log, diag, key, "schema_rom2.ron not found (twai_mod/data or twai_dev/data)")
        return {"status": "failed", "error": "no schema"}
    if not _LOCK.acquire(False):
        return {"status": "running"}
    try:
        t = threading.Thread(target=_job, name="twai_autobuild", daemon=True,
                             args=(c, game, mods, fp, key, locs, to_dump, dirty, st or {}, log, diag))
        _JOB["thread"], _JOB["last"] = t, None
        log("Unit data: auto build started for %s" % (", ".join(sorted(set(to_dump) | set(dirty))) or
                                                       "battle packs " + (", ".join(ch.get("active") or []) or "none")))
        t.start()
    except Exception:
        _LOCK.release()
        raise
    return plan


def _save_state(c, fp, dumps, dirty, set_name, in_folder):
    dumps = {k.lower(): v for k, v in (dumps or {}).items()}
    for n, s, t in fp:   # packs present in the dump: their dump is taken as of this fingerprint
        if s is not None and n.lower() in in_folder and n.lower() not in dumps:
            dumps[n.lower()] = [s, t]
    _write_json(c["state"], {"fp": fp, "dumps": dumps, "dirty": sorted(dirty), "set": set_name,
                             "time": time.strftime("%Y-%m-%d %H:%M:%S")})


def run_dump(items, dump):
    """twai_packdump.dump_packs (tests replace it)."""
    import twai_packdump as PD
    return PD.dump_packs(items, dump)


def run_build(c, argv):
    """twai_units_build.py in its own process (no GIL fight with the commander's tick). Output to twai_autobuild_log.txt."""
    script = os.path.join(c["code"], "twai_units_build.py")
    flags = 0x08004000 if os.name == "nt" else 0   # CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS (game runs)
    with open(c["log"], "a", encoding="utf-8") as lf:
        lf.write("\n%s twai_units_build.py %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), " ".join(argv)))
        lf.flush()
        r = subprocess.run([sys.executable, script] + list(argv), stdout=lf, stderr=subprocess.STDOUT, cwd=c["code"],
                           creationflags=flags, timeout=BUILD_TIMEOUT_S)
    if r.returncode:
        raise RuntimeError("twai_units_build.py exit %d (see %s)" % (r.returncode, c["log"]))


def battle_packs(dump):
    """Packs of the dump folder with battle tables (the definition of twai_units_build)."""
    import twai_units_build as B
    return B.battle_packs_of_dump(dump)


def ref_name(man, tmpl=None):
    """Name of the reference set: the manifest's, else the template's, else dei."""
    return man.get("ref") or (tmpl or {}).get("ref") or "dei"


def plan_builds(man, mods, dirty, used_mods, out, tmpl=None, base=None):
    """[(set name, extra argv, note)] after the dump: the active set (or a new auto set) and every set whose battle
    packs changed, the reference set first. REL2: tmpl = the data-free template (its sets count for the name of the
    active set; its reference set is built first when it is missing and its battle packs are all in mods)."""
    uni = {x.lower() for x in man.get("battle_pack_universe", [])}
    active = [m for m in mods if m.lower() in uni]
    built_sets = man.get("sets") or {}
    sets = dict((tmpl or {}).get("sets") or {})
    sets.update(built_sets)   # a built set wins over its template definition
    al = sorted(x.lower() for x in active)
    exact = next((n for n, s in sorted(sets.items())
                  if sorted(x.lower() for x in s.get("battle_packs", [])) == al), None)
    dl = {d.lower() for d in dirty}
    base = list(base or BASE_PACKS)   # PACK2 fix: the game packs of this PC, highest priority first
    game_dirty = any(is_game_pack(d, base) for d in dl)   # DB1: a new game pack (update or lost dump) touches every set
    ref = ref_name(man, tmpl)
    rdef, ml = sets.get(ref) or {}, {m.lower() for m in mods}
    ref_new = bool(tmpl and not has_units(man, ref, out) and rdef.get("packs") and rdef.get("battle_packs")
                   and all(p.lower() in ml for p in rdef["battle_packs"]))   # REL2: reference set first on this PC
    builds = []
    for n, s in sorted(built_sets.items()):
        if n != exact and (game_dirty or any(p.lower() in dl for p in s.get("battle_packs", []))) and s.get("packs"):
            builds.append((n, ["--packs"] + with_base(s["packs"], base), s.get("note", "")))
    if ref_new and ref != exact:
        builds.append((ref, ["--packs"] + with_base(rdef["packs"], base), rdef.get("note", "")))
    if exact is None:
        builds.append((auto_name(active), ["--used-mods", used_mods, "--base-packs"] + base,
                       "auto build %s: %s" % (time.strftime("%Y-%m-%d"), ", ".join(active) or "no battle mods, vanilla Rome 2")))
    elif (game_dirty or any(p.lower() in dl for p in sets[exact].get("battle_packs", []))
          or not has_units(man, exact, out) or not has_deployables(man, exact, out) or ref_new):   # REL2: a set built before the reference set gets its scale maps now
        builds.append((exact, ["--used-mods", used_mods, "--base-packs"] + base, sets[exact].get("note", "")))
    builds = list({b[0]: b for b in builds}.values())   # one build per set name (the last plan of a name wins)
    builds.sort(key=lambda b: b[0] != ref)
    return builds, active


def _dump(c, items, fp, dumps, log):
    recs = run_dump([loc for _n, loc in items], c["dump"]) if items else []
    for r in recs or []:
        if r.get("error"):
            log("Unit data: auto build: pack %s not readable: %s" % (r.get("pack"), r["error"]))
    fpd = {n.lower(): [s, t] for n, s, t in fp}
    for n, loc in items:
        st = os.stat(loc[1])
        dumps[n.lower()] = fpd.get(n.lower(), [st.st_size, int(st.st_mtime)])


def _universe(c, man, dumped_now):
    """Manifest battle_pack_universe and dumped after a dump: a redumped pack is in the universe only if its dump
    holds battle tables now."""
    bpn = battle_packs(c["dump"])
    bp, low = {x.lower() for x in bpn}, {n.lower() for n in dumped_now}
    uni = {x for x in man.get("battle_pack_universe", []) if x.lower() in bp or x.lower() not in low}
    uni |= set(bpn)
    man["battle_pack_universe"] = sorted(uni)
    man["dumped"] = sorted(set(man.get("dumped", [])) | set(dumped_now))


def _set_files(man_path, name):
    return dict((((_read_json(man_path) or {}).get("sets") or {}).get(name) or {}).get("files") or {})


def _guarded_build(c, man_path, name, argv, log):
    """DB1: run_build with the shrink guard. The old files of the set and the manifest are copied aside first; a
    rebuilt table with fewer than SHRINK_MIN of the old entries puts them all back. True: the new files stay."""
    import shutil
    import tempfile
    files = _set_files(man_path, name)
    old = table_counts(c["out"], files)
    bak = tempfile.mkdtemp(prefix="twai_ab_")
    try:
        saved = []
        for f in sorted(set(files.values())) + [os.path.basename(man_path)]:
            if os.path.isfile(os.path.join(c["out"], f)):
                shutil.copy2(os.path.join(c["out"], f), os.path.join(bak, f))
                saved.append(f)
        def restore():
            for f in saved:   # copy next to the target, then os.replace: the commander never reads a half file
                dst = os.path.join(c["out"], f)
                shutil.copy2(os.path.join(bak, f), dst + ".tmp")
                os.replace(dst + ".tmp", dst)
        try:
            run_build(c, argv)
            if name not in ((_read_json(man_path) or {}).get("sets") or {}):
                raise RuntimeError("set %s is not in the manifest after the build" % name)
        except Exception:
            restore()   # Z30: a failed build keeps the last good files of the set and the manifest
            raise
        shrunk = shrunk_tables(old, table_counts(c["out"], _set_files(man_path, name)))
        if not shrunk:
            return True
        restore()
        log("Unit data: auto build WARNING: set %s: %s (under %d %% of the old file): kept the old files" % (
            name, ", ".join("%s %d of %d" % s for s in shrunk), round(SHRINK_MIN * 100)))
        return False
    finally:
        shutil.rmtree(bak, ignore_errors=True)


def _job(c, game, mods, fp, key, locs, to_dump, dirty, st, log, diag):
    t0 = time.time()
    try:
        dumps = dict(st.get("dumps") or {})
        _dump(c, [(n, locs[n]) for n in to_dump], fp, dumps, log)
        if to_dump:   # dump done: remember it now, so a failed build needs no new dump next time
            _write_json(c["state"], dict(st, dumps=dumps, dirty=sorted(dirty), fp=st.get("fp")))
        man_path = os.path.join(c["out"], US.MANIFEST)
        man = _read_json(man_path) or {}
        tmpl = D.load_template(c["code"]) if D.REL2_ON else None   # REL2: set names and the reference set
        done = list(to_dump)
        _universe(c, man, done)
        builds, active = plan_builds(man, mods, dirty, c["used_mods"], c["out"], tmpl, c.get("base"))
        if builds:   # packs the builds read but this PC has not dumped yet (the game packs, a fresh PC)
            have = dumped_in_folder(c["dump"])
            need = list(mods) + list(c.get("base") or BASE_PACKS) + [p for _n, x, _t in builds if x[0] == "--packs"
                                                                      for p in x[1:]]
            wdirs = working_dirs(c["used_mods"])
            miss = []
            for n in dict.fromkeys(need):
                loc = locs.get(n) or resolve(game, n, wdirs, c["workshop"])
                if loc and n.lower() not in have:
                    miss.append((n, loc))
            if miss:
                _dump(c, miss, fp, dumps, log)
                done += [n for n, _l in miss]
                _universe(c, man, done)
                builds, active = plan_builds(man, mods, dirty, c["used_mods"], c["out"], tmpl, c.get("base"))
        if man.get("sets") and done:
            _write_json(man_path, man)
        ref = ref_name(man, tmpl)
        have = dumped_in_folder(c["dump"]) if builds else set()
        built, kept = [], []
        for name, extra, note in builds:
            need = extra[1:] if extra[0] == "--packs" else [m for m in mods if m in locs] + list(c.get("base") or BASE_PACKS)
            absent = [p for p in need if p.lower() not in have]
            if absent:   # DB1: the build would lack the tables of these packs
                kept.append(name)
                log("Unit data: auto build WARNING: set %s: %s not in the dump and not on this PC: kept the old files"
                    % (name, ", ".join(absent)))
                continue
            argv = ["--dump", c["dump"], "--schema", c["schema"], "--set", name, "--ref", ref, "--out", c["out"],
                    "--note", note] + (["--ammo", c["ammo"]] if os.path.isfile(c["ammo"]) else []) + extra
            (built if _guarded_build(c, man_path, name, argv, log) else kept).append(name)
        names = [b[0] for b in builds]
        _write_json(c["state"], {"fp": fp, "dumps": dumps, "dirty": [], "set": names[-1] if names else st.get("set"),
                                 "time": time.strftime("%Y-%m-%d %H:%M:%S")})
        _JOB["last"] = {"status": "done", "builds": built, "kept": kept, "dumped": done, "active": active}
        log("Unit data: auto build done: set %s in %.0f s%s" % (
            ", ".join(built) or ("none built" if kept else "none needed"), time.time() - t0,
            "; kept the old files of %s" % ", ".join(kept) if kept else ""))
    except Exception as e:  # noqa
        _JOB["last"] = {"status": "failed", "error": str(e)}
        _fail(log, diag, key, "%s: %s" % (type(e).__name__, e))
    finally:
        _LOCK.release()


def status(game, here=None, cfg=None):
    """REL2: 'new' (no build on this PC yet), 'changed' (the mod list differs from the last build), 'same',
    'no used_mods' or 'off'. Cheap (a few file stats), writes nothing."""
    if not AUTOBUILD_ON:
        return "off"
    c = config(game, here, cfg)
    mods = US.read_used_mods(game)
    if mods is None:
        return "no used_mods"
    st = _read_json(c["state"])
    if not st or not st.get("fp"):
        return "new"
    return "same" if fingerprint(game, mods, c)[0] == st.get("fp") else "changed"


def install_build(game, here=None, log=print, cfg=None, timeout=BUILD_TIMEOUT_S):
    """REL2: the first unit build at install time, in the foreground. Returns (check result, job result or None)."""
    here = here or CODE
    r = check(game, here, US.choose(game, here), log, None, cfg)
    res = wait(timeout) if r.get("status") == "build" else None
    return r, res


if __name__ == "__main__":   # REL2: python twai_autobuild.py status|build [--dir <game folder>]
    import argparse
    ap = argparse.ArgumentParser(description="AB1 unit data: status word or a build in the foreground (REL2)")
    ap.add_argument("what", choices=("status", "build"))
    ap.add_argument("--dir", default=None, help="game folder (default: twai_paths.game_dir())")
    a = ap.parse_args()
    g = a.dir or P.game_dir()
    if not g:
        print("no game folder")
        sys.exit(2)
    if a.what == "status":
        print(status(g))
        sys.exit(0)
    r, res = install_build(g)
    print((res or r).get("status"))
    sys.exit(0 if (res or r).get("status") in ("done", "ok", "state") else 1)
