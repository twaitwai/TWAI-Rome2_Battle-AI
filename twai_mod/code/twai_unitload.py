# -*- coding: utf-8 -*-
"""twai_unitload.py - Z30 (2026-11-25): unit values from the active load order at every start.

The game merges the db tables of its packs row by row: the pack highest in the load order wins (the first "mod" line
of used_mods.txt, the game's data.pack last). TWAI does the same with the code that was already there:
  twai_unitset.choose (Z18d)  picks the unit data set whose battle packs match used_mods.txt,
  twai_autobuild.check (AB1)  fingerprints the packs (name, size, mtime: the cache key), dumps new or changed packs
                              and builds the set in a background thread (twai_units_build.py with twai_dbmerge.DB,
                              which lets the first pack win per row),
Z30 adds on top. prepare() is called by twai_general2.load_units at the start and before every battle:
  - it waits for a running build of the active mods (WAIT_START_S at the first call, WAIT_BATTLE_S before a battle)
    and then chooses again; if the build is slower, TWAI plays with the set chosen before and takes the new one at the
    next load_units;
  - a new order of two or more battle packs rebuilds their set (the packs go on the AB1 dirty list), because the
    order decides which pack wins a row;
  - it checks the units file of the chosen set (readable json with unit types). A missing, broken or empty file gives
    E604 and the last good set (twai_unitload_state.json in the data folder), else the default set, else the old file,
    and a broken set is rebuilt once in the background; a failed build keeps the last good files (twai_autobuild);
  - it logs one line whenever it changes: "Unit data: built from 3 packs (...), 6232 types, cache fresh (set dei)".
Vanilla Rome 2 is the case without battle mods: the set "vanilla" (twai_autobuild.auto_name) built from the game packs
(twai_autobuild.base_packs). PACK2 fix 08.12.: data_rome2.pack is read too, before data.pack (patch before release):
on the beta update data.pack holds no db tables and the old shortcut "data_rome2.pack is the same" gave an empty set.
No unit value is written here: the values come only from the set files (CLAUDE.md rule 4).
"""
import json
import os
import time

import twai_autobuild as AB
import twai_paths as P
import twai_unitset as US

Z30_ON = True   # Z30 switch: False = the Z18d choice plus the AB1 background build as before
Z30B_ON = True  # Z30b switch: the main loop watches used_mods.txt and starts the unit data check at once on a change
WATCH_EVERY_S = 5.0   # Z30b: look at used_mods.txt at most this often
_WATCH = {"next": 0.0, "sig": "unset"}   # Z30b: next look (time.time) and the last seen (mtime_ns, size) or None

WAIT_START_S = 60    # first call of the process: wait at most this long for a build of the active mods
WAIT_BATTLE_S = 10   # before a battle
STATE = "twai_unitload_state.json"   # last good set (data folder, git-ignored)

_RUN = {"first": True, "line": None, "repair": set()}
_VALID = {}   # (path, size, mtime_ns) -> unit types in the file (0: not usable)

STATUS = {"ok": "cache fresh", "state": "cache fresh", "no used_mods": "no used_mods.txt in the game folder",
          "failed earlier": "build failed earlier (E603)", "failed": "build failed (E603)",
          "error": "build check failed (E603)", "off": "auto build off"}


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, TypeError):
        return None


def _warn(diag, code, detail):
    try:
        if diag is not None:
            diag.warn(code, detail)
    except Exception:  # noqa
        pass


def state_path(game):
    return P.data_path(game, STATE, write=True)


def unit_types(path):
    """Unit types in a units file (0: missing, unreadable or empty). Cached per file version."""
    try:
        st = os.stat(path)
    except (OSError, TypeError, ValueError):
        return 0
    k = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    if k not in _VALID:
        obj = _read_json(path)
        _VALID[k] = sum(1 for v in obj.values() if isinstance(v, dict)) if isinstance(obj, dict) else 0
    return _VALID[k]


def source_packs(man, name):
    """Packs that gave the values of a set, in load order: its battle packs and the game packs."""
    s = ((man or {}).get("sets") or {}).get(name) or {}
    keep = {p.lower() for p in s.get("battle_packs") or []}
    return [p for p in s.get("packs") or [] if p.lower() in keep or AB.is_game_pack(p)]   # PACK2 fix: data_rome2 too


def order_changed(ch, man):
    """The active battle packs when the exact set was built with two or more of them in another order, else []."""
    s = ((man or {}).get("sets") or {}).get(ch.get("set")) or {}
    built = [p.lower() for p in s.get("battle_packs") or []]
    act = [p.lower() for p in ch.get("active") or []]
    return list(ch["active"]) if ch.get("exact") and len(act) >= 2 and built != act else []


def mark_dirty(game, here, packs, cfg=None):
    """Puts packs on the AB1 dirty list (the next AB.check rebuilds the sets with them). True if the list changed."""
    c = AB.config(game, here, cfg)
    st = AB._read_json(c["state"]) or {}
    dirty = set(st.get("dirty") or [])
    new = dirty | {p.lower() for p in packs}
    if new == dirty:
        return False
    st["dirty"] = sorted(new)
    AB._write_json(c["state"], st)
    return True


def own_units(ch, man, man_path):
    """The units file of the choice is the set's own file (twai_unitset.choose puts the old file in when it is missing)."""
    if not ch.get("set"):
        return True
    f = ((((man or {}).get("sets") or {}).get(ch["set"]) or {}).get("files") or {}).get("units")
    u = ch["files"].get("units")
    return bool(f and u and man_path) and os.path.normcase(os.path.abspath(u)) == os.path.normcase(
        os.path.abspath(os.path.join(os.path.dirname(man_path), f)))


def set_choice(game, name, man, man_path, how):
    """A choice dict like twai_unitset.choose for one set of the manifest; None if the set or its units file is missing."""
    s = ((man or {}).get("sets") or {}).get(name)
    if not s or not man_path:
        return None
    base = os.path.dirname(man_path)
    files = {k: os.path.join(base, f) for k, f in (s.get("files") or {}).items() if os.path.isfile(os.path.join(base, f))}
    if "units" not in files:
        return None
    return {"set": name, "files": files, "note": s.get("note", ""), "maps": s.get("maps", {}), "exact": False,
            "warn": [], "mods": None, "active": [], "how": how}


def legacy_choice(game, here):
    """The old single files (twai_units.json ...) as a choice dict; None if there is no units file."""
    files = {}
    for k, name in US.LEGACY.items():
        for p in (P.data_path(game, name), os.path.join(game, name), os.path.join(here, name) if here else None):
            if p and os.path.isfile(p):
                files[k] = p
                break
    if "units" not in files:
        return None
    return {"set": None, "files": files, "note": "", "maps": {}, "exact": False, "warn": [], "mods": None,
            "active": [], "how": "old file"}


def fallback(game, here, ch, man, man_path):
    """Z30: the last good set, the default set, any other set, the old file: the first whose units file is usable."""
    last = _read_json(state_path(game)) or {}
    names = [last.get("set"), (man or {}).get("default")] + sorted(((man or {}).get("sets") or {}))
    for name in dict.fromkeys(n for n in names if n and n != ch.get("set")):
        alt = set_choice(game, name, man, man_path, "last good" if name == last.get("set") else "fallback")
        if alt and unit_types(alt["files"]["units"]):
            return alt
    alt = legacy_choice(game, here)
    if alt and unit_types(alt["files"]["units"]):
        return alt
    return None


def remember(game, ch, n, src):
    """Writes the last good set (only when it changed)."""
    p = state_path(game)
    old = _read_json(p) or {}
    units = os.path.basename(ch["files"].get("units") or "")
    if old.get("set") == ch["set"] and old.get("units") == units and old.get("types") == n:
        return
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"set": ch["set"], "units": units, "types": n, "packs": src,
                   "time": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def prepare(game, here=None, log=print, diag=None, cfg=None, wait=None):
    """Z30: the unit data choice for load_units (the dict of twai_unitset.choose plus 'z30'). Never raises.
    wait: seconds to wait for a running build (default WAIT_START_S at the first call, then WAIT_BATTLE_S)."""
    first, _RUN["first"] = _RUN["first"], False
    _WATCH["sig"] = mods_sig(game)   # Z30b: the watch compares with the file this check saw
    if wait is None:
        wait = WAIT_START_S if first else WAIT_BATTLE_S
    try:
        return _prepare(game, here, log, diag, cfg, wait)
    except Exception as e:  # noqa
        _warn(diag, "E604", "Z30 check: %s: %s" % (type(e).__name__, e))
        ch = US.choose(game, here)
        ch["z30"] = {"status": "check failed", "types": None, "packs": [], "fallback": None, "line": None}
        return ch


def mods_sig(game):
    """Z30b: (mtime_ns, size) of used_mods.txt in the game folder, None without the file."""
    try:
        st = os.stat(os.path.join(P.game_root(game), US.USED_MODS))   # XDIR1
        return (st.st_mtime_ns, st.st_size)
    except (OSError, TypeError, ValueError):
        return None


def watch_mods(game, here=None, log=print, diag=None, now=None):
    """Z30b: called every loop turn of the commander. At most every WATCH_EVERY_S it stats used_mods.txt; when the
    file is new or changed since the last check, prepare(wait=0) starts the AB1 check (dump and build run in the
    background), so the next battle finds the fresh set. Never waits, never raises. True when a check was started."""
    try:
        if not (Z30_ON and Z30B_ON):
            return False
        now = time.time() if now is None else now
        if now < _WATCH["next"]:
            return False
        _WATCH["next"] = now + WATCH_EVERY_S
        sig = mods_sig(game)
        if _WATCH["sig"] == "unset" or sig == _WATCH["sig"]:
            _WATCH["sig"] = sig
            return False
        _WATCH["sig"] = sig
        if sig is None:   # file gone: nothing to check, the next battle chooses as usual
            return False
        log("Z30b: used_mods.txt changed, unit data check started")
        prepare(game, here, log, diag, wait=0)
        return True
    except Exception as e:  # noqa
        _warn(diag, "E604", "Z30b watch: %s: %s" % (type(e).__name__, e))
        return False


def _prepare(game, here, log, diag, cfg, wait):
    ch = US.choose(game, here)
    man, man_path = US.load_manifest(game)
    status = STATUS["off"]
    if AB.AUTOBUILD_ON:
        moved = order_changed(ch, man)
        if moved and mark_dirty(game, here, moved, cfg):
            log("Unit data: the game loads the battle packs in a new order (%s): set %s is built again" % (
                ", ".join(moved), ch["set"]))
        r = AB.check(game, here, ch, log, diag, cfg)
        status = STATUS.get(r.get("status"), r.get("status"))
        if r.get("status") in ("build", "running") or AB.busy():
            last = AB.wait(wait)
            if AB.busy():
                status = "building in the background"
            else:
                last = last or {}
                ch = US.choose(game, here)
                man, man_path = US.load_manifest(game)
                if last.get("status") != "done":
                    status = STATUS["failed"]
                elif ch.get("set") in (last.get("kept") or []):
                    status = "build kept the last good files"
                else:
                    status = "rebuilt now" if ch.get("set") in (last.get("builds") or []) else STATUS["ok"]
    n = unit_types(ch["files"].get("units")) if own_units(ch, man, man_path) else 0
    note = None
    if n == 0:
        bad = ch["files"].get("units") or "none"
        if AB.AUTOBUILD_ON and ch.get("exact") and ch["set"] not in _RUN["repair"]:   # rebuild it once, in the background
            _RUN["repair"].add(ch["set"])
            s = ((man or {}).get("sets") or {}).get(ch["set"]) or {}
            if mark_dirty(game, here, s.get("battle_packs") or AB.BASE_PACKS[:1], cfg):
                AB.check(game, here, ch, log, diag, cfg)
        alt = fallback(game, here, ch, man, man_path)
        note = "units file %s of set %s missing, broken or empty: %s" % (
            os.path.basename(bad), ch.get("set") or "-",
            "set %s (%s)" % (alt["set"], alt["how"]) if alt and alt["set"] else
            "old file %s" % alt["files"]["units"] if alt else "no usable unit data")
        _warn(diag, "E604", note)
        if alt:
            alt["mods"], alt["active"] = ch.get("mods"), ch.get("active")
            alt["warn"] = list(ch.get("warn") or [])
            ch = alt
            n = unit_types(ch["files"]["units"])
    elif ch.get("set") and ch.get("exact"):
        remember(game, ch, n, source_packs(man, ch["set"]))
    src = source_packs(man, ch.get("set"))
    if ch.get("set"):
        line = "Unit data: built from %d packs (%s), %d types, %s (set %s)" % (
            len(src), ", ".join(src) or "-", n, status, ch["set"])
        if not ch.get("exact"):
            line += "; not built for the active mods (battle packs: %s)" % (
                ", ".join(ch.get("active") or []) or ("unknown" if ch.get("mods") is None else "none"))
    else:
        line = "Unit data: old file %s, %d types, %s" % (ch["files"].get("units") or "-", n, status)
    if note:
        line += "; fallback: " + note
    if line != _RUN["line"]:
        _RUN["line"] = line
        try:
            log(line)
        except Exception:  # noqa
            pass
    ch["z30"] = {"status": status, "types": n, "packs": src, "fallback": note, "line": line}
    return ch
