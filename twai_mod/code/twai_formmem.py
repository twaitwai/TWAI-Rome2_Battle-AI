"""twai_formmem.py - FORM1: formation state (phalanx, shield wall, testudo) from Rome2 memory, next to MOR1.

Rome 2 gives TWAI no reliable getter for the active formation (the PH4 read-back after a toggle mostly says "sa=none"),
so PH1 (twai_phalanx.py) keeps a belief from its own toggles and speed evidence. This module turns a field of the unit
object into a fact once its place is known. The place comes from the MOR1 probe (config.json "mor1_probe": true) and
the analyzer twai_dev/tools/twai_formprobe.py (owner game test G-FORM1). Three parts:

1. Helper side (twai_fatmem.py, the elevated admin process): with FORM1_OFFSET set, helper_step() adds "form" (the raw
   value: a byte, one bit of it, or an i32) to every unit of twai_fatigue_mem.json (ver stays 1; FM1c and MOR1 ignore
   the key).
2. TWAI side: formation_fact(tac, uid, st) = True (in formation), False (not), None (not known: no offset, no fresh
   reading, a raw value in neither list, a reading not written FORM1_SETTLE_S after TWAI's own last ability toggle,
   cavalry: riders are not in the file).
3. PH1 hook (twai_phalanx.unit, after the speed evidence, before the toggle decision): ph1_fact() makes the fact the
   belief. Log "FORM1: A1.3 phalanx on (game memory, belief was off)" when the fact corrects the belief.
FORM1_OFFSET None or FORM1_ON False: no file read, no state, no log; PH1 exactly as before.
Units are matched to file units with twai_fatsync (the transform FM1c locked, else the best one), as MOR1 does.
No import of twai_tactics. Nothing here raises into the caller.
"""
import json
import os
import struct
import time

FORM1_ON = True             # FORM1: PH1 takes the formation from game memory (no effect while FORM1_OFFSET is None)
FORM1_SPACE = "u"           # "u": offset from the unit pointer, "s": in the soldier object (most common value)
FORM1_OFFSET = 0x49c        # 02.12.: twai_formprobe.py on G-MOR1 session 20261201_000321: bit 0 flipped at 20 of 20 phalanx toggles (8 units), never without one; twin u+0x4dc; G-FORM1 confirms
FORM1_KIND = "bit"          # "byte" (u8), "bit" (bit FORM1_BIT of the byte at FORM1_OFFSET), "i32"
FORM1_BIT = 0
FORM1_ON_VALUES = (1,)      # raw values that mean "in formation" (bit: (1,) or (0,))
FORM1_OFF_VALUES = (0,)     # raw values that mean "not in formation"; one list empty: every other value is the other
FORM1_SETTLE_S = 2.0        # a reading counts only when the file was written this long after TWAI saw its own toggle
STALE_S = 12.0              # a reading whose file time is older than this is not used (the helper writes every 5 s)
SYNC_S = 1.0                # wall clock seconds between two checks of the file
KINDS = {"byte": 1, "bit": 1, "i32": 4}
FILE_OVERRIDE = None        # tests: full path of twai_fatigue_mem.json
clock = time.time


def configured():
    return (FORM1_ON and FORM1_OFFSET is not None and FORM1_KIND in KINDS and FORM1_SPACE in ("u", "s")
            and bool(FORM1_ON_VALUES or FORM1_OFF_VALUES))


def decode(raw):
    """Raw value of the configured kind from the bytes at FORM1_OFFSET, or None."""
    n = KINDS.get(FORM1_KIND)
    if not raw or n is None or len(raw) < n:
        return None
    if FORM1_KIND == "i32":
        return struct.unpack_from("<i", raw, 0)[0]
    b = raw[0]
    return (b >> FORM1_BIT) & 1 if FORM1_KIND == "bit" else b


def fact_of(raw):
    """True / False / None for a raw value."""
    if raw is None:
        return None
    if raw in FORM1_ON_VALUES:
        return True
    if raw in FORM1_OFF_VALUES:
        return False
    if not FORM1_OFF_VALUES:
        return False
    if not FORM1_ON_VALUES:
        return True
    return None


# ---------------------------------------------------------------- helper side (twai_fatmem.py)
def helper_step(core, now, units, objs, layout):
    """twai_fatmem.FatMem.cycle, after MOR1: adds "form" (raw) to each unit dict. Returns the units. Never raises."""
    if not configured():
        return units
    try:
        o_unit, o_live, o_dead = layout
        n = KINDS[FORM1_KIND]
        men = {}
        if FORM1_SPACE == "s":
            for d in objs:
                if struct.unpack_from("<I", d, o_live)[0] != 0 and not d[o_dead] & 0x80:
                    men.setdefault(struct.unpack_from("<I", d, o_unit)[0], []).append(d)
        for u in units:
            try:
                p = int(str(u["ptr"]), 16)
                if FORM1_SPACE == "u":
                    v = decode(core.src.read(p + FORM1_OFFSET, n))
                else:
                    vals = [decode(d[FORM1_OFFSET:FORM1_OFFSET + n]) for d in men.get(p, [])]
                    vals = [x for x in vals if x is not None]
                    v = max(sorted(set(vals)), key=vals.count) if vals else None
                if v is not None:
                    u["form"] = int(v)
            except Exception:  # noqa
                continue
    except Exception:  # noqa
        pass
    return units


# ---------------------------------------------------------------- TWAI side
def file_path():
    if FILE_OVERRIDE:
        return FILE_OVERRIDE
    import twai_fatsync as FS
    return FS.file_path()


def parse(text, now):
    """{ptr: raw form}, the file units for the match, file time; or None, None, None (broken, stale, not ok)."""
    import twai_moralemem as MM
    fus, ftime = MM.parse(text, now)          # the MOR1 checks: ver 1, status ok, fresh time, sane units
    if fus is None:
        return None, None, None
    forms = {}
    for e in json.loads(text).get("units") or []:
        v = e.get("form") if isinstance(e, dict) else None
        if isinstance(v, int) and not isinstance(v, bool):
            forms[str(e.get("ptr"))] = v
    return forms, fus, ftime


class FormMem:
    def __init__(self):
        self.last_tick = None
        self.next_t = None
        self.mtime = None
        self.read = {}          # uid -> (raw form, file time)
        self.seen = {}          # uid -> (ability_t tick, wall clock when TWAI saw that toggle)
        self.said = {}          # uid -> fact of the last log line
        self.err = False

    def reset(self):
        self.next_t = self.mtime = None
        self.read, self.seen, self.said = {}, {}, {}

    def sync(self, tac, st):
        tick = st.get("tick")
        if tick is not None and self.last_tick is not None and tick < self.last_tick:
            self.reset()        # a new battle
        if tick is not None:
            self.last_tick = tick
        now = clock()
        if self.next_t is not None and now < self.next_t:
            return
        self.next_t = now + SYNC_S
        path = file_path()
        try:
            mt = os.stat(path).st_mtime_ns if path else None
        except OSError:
            mt = None
        if mt is None or mt == self.mtime:
            return
        self.mtime = mt
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                forms, fus, ftime = parse(f.read(), now)
        except (OSError, ValueError):
            return
        if not forms:
            return
        import twai_fatsync as FS
        fat = getattr(tac, "fatigue", None)
        sus = FS.state_units(fat, st)
        tf = getattr(getattr(fat, "__dict__", {}).get("_fm1c"), "tf", None)
        m = FS.match(sus, fus, tf) if tf else None
        if not m or len(m) < FS.RECHECK_SHARE * len(sus):
            name, m = FS.best(sus, fus)
            if name is None or len(m) < FS.ACCEPT_MIN or len(m) < FS.ACCEPT_SHARE * len(sus):
                m = {}
        for uid, e in m.items():
            if e["ptr"] in forms:
                self.read[uid] = (forms[e["ptr"]], ftime)

    def fact(self, tac, uid):
        sent = (getattr(tac, "ability_t", None) or {}).get(uid)
        now = clock()
        if sent is not None and (uid not in self.seen or self.seen[uid][0] != sent):
            self.seen[uid] = (sent, now)          # an own ability toggle: older readings do not show it yet
        r = self.read.get(uid)
        if r is None or now - r[1] > STALE_S:
            return None
        if uid in self.seen and r[1] < self.seen[uid][1] + FORM1_SETTLE_S:
            return None
        return fact_of(r[0])


def _log(tac, text):
    lg = getattr(tac, "log", None)
    if callable(lg):
        try:
            lg(text)
        except Exception:  # noqa
            pass


def _mem(tac):
    fm = tac.__dict__.get("_form1")
    if fm is None:
        fm = tac._form1 = FormMem()
    return fm


def formation_fact(tac, uid, st=None):
    """True: the unit is in its formation (game memory), False: not, None: not known. st: the state of this tick
    (reads the file at most every SYNC_S). No offset configured: None at once."""
    if not configured():
        return None
    fm = None
    try:
        fm = _mem(tac)
        if st is not None:
            fm.sync(tac, st)
        return fm.fact(tac, uid)
    except Exception as ex:  # noqa
        if fm is not None and not fm.err:
            fm.err = True
            _log(tac, "FORM1: error %s: %s (formation from memory skipped)" % (type(ex).__name__, ex))
        return None


def ph1_fact(tac, S, uid, st):
    """Hook in twai_phalanx.unit before the toggle decision: the formation read from game memory becomes the belief
    (sure). Returns the fact or None (belief untouched)."""
    f = formation_fact(tac, uid, st)
    if f is None:
        return None
    try:
        b = "on" if f else "off"
        old, fm = S.belief.get(uid), _mem(tac)
        if old != b or not S.sure.get(uid):
            import twai_phalanx as PH
            PH._set(tac, S, uid, b, None, None)
            if old != b and fm.said.get(uid) != b:
                _log(tac, "FORM1: %s phalanx %s (game memory, belief was %s)" % (uid, b, old))
        fm.said[uid] = b      # the last fact: no new line when the speed evidence flips the belief and the fact back
    except Exception:  # noqa
        return None
    return f


def reading(tac, uid):
    """(raw form, file time) of the last reading of a unit, or None (diagnosis and tests)."""
    fm = tac.__dict__.get("_form1") if hasattr(tac, "__dict__") else None
    return None if fm is None else fm.read.get(uid)
