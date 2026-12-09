"""twai_framer.py - CLT1: Claude hears when the engine changes its frame (the tell half of ARB6).

Why: owner 02.12.: the engine (GATHER1, FC1, DEF2, ...) changed Claude's anchor, face, posture or phase in silence,
so Claude planned on a frame that no longer stood. CLT1 compares the engine's frame with Claude's last plan and tells
Claude in its next ask. Levels normal and hard only (Claude plans); no prompt file change. ARB6 later adds the decision
in this module and puts the winner into the same line (CRITIC_2 "CLT1 placement").
Frame: tac.anchor, the heading of tac.face from the anchor, tac.plan["posture"], tac.phase (army level; PT2 keeps the
per-unit task changes).
- baseline(cmd, st): Commander.collect right after ADV3's after_plan, only for Claude's plans (level easy and the LP1
  and LV6 local plans call tac.set_plan elsewhere and set no baseline). State tac._clt.
- Wrappers: attach(log) wraps the frame writers of WRITERS once per process (Commander.__init__); each wrapped call
  snapshots the frame before and after, which also catches the tuple writes (tac.anchor, tac.face = ...) of FORT1,
  VIL1, RIV1, SEEK1 and GATHER1. The innermost named writer of a change wins; set_plan is weak (the caller that holds
  it, e.g. LV6 or LR1 through twai_whiteflag.local_set_plan, names it). Names are the ARB0 owner_of names where ARB0
  knows the module's group prefix, else the package ID. Without a baseline a wrapper only passes the call through.
- Normal progression: the own body of Tactician.update_phase (phase form, advance, hold, engage, pursuit and the
  advance step of anchor and face) moves the baseline along and is never told (anchor and face count from the moved
  baseline or Claude's own frame, the nearer one, so a GATHER1 pin against advance steps stays its real distance); a dimension an inner writer (TERR2b,
  DA1, DEF2, UF1, DW1) touched in the same call stays that writer's. Its own posture flip (enemy waits 120 s) is told
  as "the wait rule". RQ1's quick answer is Claude's own: it moves the baseline too.
- detect(cmd, st): Commander.tick right after tac.step, field ticks only (st["pa1_field"]). Anchor moved more than
  FRAME_ANCHOR_M (ARB0b move threshold), face turned more than FRAME_FACE_DEG, posture or phase changed: one log line
  "CLT1: ..." per new change, and the text goes to twai_advtell.frame_note. A "form" phase that comes with an anchor
  jump over FRAME_JUMP_M (the set_plan rule) is part of the anchor item ("the line forms anew"), not its own item.
- Tell: twai_advtell.brief_lines puts ONE line "ENGINE CHANGES SINCE YOUR PLAN: ..." first into the next briefing,
  pending until Claude's valid answer (ADV3 logic), inside the shared ADV3_MAX_LINES budget.
Switch FRAME_MODE: "tell" = CLT1 only, "off" = today (no wrappers, no baseline, no line), "live" (default, owner
04.12.) = tell plus the ARB6 decision. Never raises ("CLT1 error", "ARB6 error").
ARB6 (REBUILD_PLAN row 18, the decide half; log "ARB6:", state tac._arb6, field ticks only):
- Resolved spot writers (anchor and face, ARB6_CLASS): GATHER1 (task), BO2 (shape) and the builders SEEK1, FORT1,
  VIL1, RIV1, AM1, DW1 (class "builder", TARGET L90: a builder sets the frame above the base while it is active).
  Everything else stays the pipeline of today and is only told: the progression of update_phase, the base terrain
  writers TERR2b and MX4, the refiners LA1, FC1, FACE1, RF1, PV1, the posture writers (all on the TARGET L89 list of
  engine reasons), the local plans LV6 and LR1, a plan reset.
- Claude's frame (the CLT1 baseline, moved by the progression, or Claude's own frame) is a standing directive (80).
  A resolved writer that puts the anchor more than FRAME_ANCHOR_M or the face more than FRAME_FACE_DEG off it wins
  only with a higher class (the builders) or when the battle is lost (twai_whiteflag.really_lost).
- Engine against engine (also level 1, no Claude frame): a higher class wins; an equal or lower class loses while
  the holder's commitment runs (twai_commit.hold_for("S"), 20 s after the holder's last write).
- One write per tick: resolve(tac, st) runs in Tactician.step right after GATHER1 and reverts a losing early change
  (anchor, face and the phase, phase_since, step_since that call set), or writes the best pending late proposal.
  Writers after the hook (BO2, SEEK1, FORT1, VIL1, RIV1, AM1, DW1) are decided at their call: a loser is reverted at
  once and kept as a proposal for the next tick's hook. A lone writer without a conflict acts as today.
- Tell: in live the CLT1 line names the winner ("(winner X over Claude's plan because ...)") and the proposals that
  were not taken ("GATHER1 proposed the anchor 20 m off: not taken, your plan holds (directive over task)").
"""
import functools
import importlib
import math
import sys

import twai_advtell as AV   # ADV3: the line goes to Claude through the refusal tell (frame kind)
import twai_arbiter as ARB  # ARB0: owner_of names of the writers

FRAME_MODE = "live"     # owner 04.12.: "off" = today; "tell" = CLT1 log and tell; "live" = tell plus ARB6 decide
FRAME_ANCHOR_M = 15.0   # anchor move told (ARB0b move threshold ARB0B_MOVE_M)
FRAME_JUMP_M = 60.0     # Tactician.set_plan: an anchor jump over 60 m forms the line anew (phase form)
FRAME_FACE_DEG = 20.0   # face turn told
DIMS = ("anchor", "face", "posture", "phase")
NORMAL, CLAUDE, WEAK = "normal", "claude", "weak"
UNKNOWN = "the engine"  # a change no wrapped writer made

# ARB6: frame class of the spot writers it resolves (classes of twai_arbclaim.CLASSES; "builder" is the TARGET L90
# stage above the base, ranked between emergency and directive). Writers not listed keep today's pipeline.
ARB6_CLASS = {"GATHER1": "task", "BO2": "shape", "SEEK1": "builder", "FORT1": "builder", "VIL1": "builder",
              "RIV1": "builder", "AM1": "builder", "DW1": "builder"}
ARB6_BUILDER = 85       # chosen: a builder while active beats Claude's base frame (TARGET L90), below emergency 90
ARB6_CLAUDE = "directive"
ARB6_WHY = {            # why a writer wins over Claude's plan (CLT1 line in live)
    "SEEK1": "no enemy in sight: the army searches and gathers",
    "FORT1": "the fort battle sets the frame", "VIL1": "the village battle sets the frame",
    "RIV1": "the river battle sets the frame", "AM1": "the ambush sets the frame",
    "DW1": "all own units are faster: keep away until the timer ends",
    "the wait rule": "the enemy waited 120 s (the S-level wait rule)", "UF1": "under missile fire the defence ends",
    "DA1": "clear superiority: the waiting army attacks", "DEF2": "a superior battle defender attacks",
    "TERR2b": "the attacker takes the best hill", "F1": "the start posture by power ratio",
}
ARB6_SAID_MAX = 200     # said keys kept per battle

# (module, attribute, name, kind). name "@<prefix>": ARB0 owner_of(<prefix>); "<src>": the 4th argument (LV6, LR1).
WRITERS = (
    ("twai_gather", "update", "GATHER1", ""),
    ("twai_seek", "apply", "@SEEK1 ", ""),
    ("twai_fort", "groups", "@FORT1 ", ""),
    ("twai_village", "groups", "@VIL1 ", ""),
    ("twai_river", "groups", "@RIV1 ", ""),
    ("twai_ambush2", "groups", "@AM1 ", ""),
    ("twai_defwait", "groups", "@DW1", ""),
    ("twai_defwait", "recheck", "@DW1", ""),
    ("twai_blockswap", "apply", "BO2", ""),
    ("twai_attackpos", "step_to", "TERR2b", ""),
    ("twai_linealign", "align", "LA1", ""),
    ("twai_frontface", "update", "FC1", ""),
    ("twai_faceguard", "update", "FACE1", ""),
    ("twai_refront", "update", "RF1", ""),
    ("twai_pivot", "pivot", "PV1", ""),
    ("twai_terrrecheck", "update", "MX4", ""),
    ("twai_defattack", "update", "DA1", ""),
    ("twai_supattack", "update", "DEF2", ""),
    ("twai_underfire", "attack", "UF1", ""),
    ("twai_posture", "apply", "F1", ""),
    ("twai_whiteflag", "local_set_plan", "<src>", ""),
    ("twai_quickask", "poll", "RQ1", CLAUDE),
    ("twai_quickask", "supersede", "RQ1", CLAUDE),
    ("twai_tactics", "Tactician.update_phase", "the wait rule", NORMAL),
    ("twai_tactics", "Tactician.set_plan", "a plan reset", WEAK),
)


def _err(tac, e):
    try:
        m = tac.__dict__.get("_clt")
        if m is not None and m.get("err"):
            return
        if m is not None:
            m["err"] = True
        tac.log("CLT1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def _name(spec):
    return ARB.owner_of(spec[1:])[0] if spec.startswith("@") else spec


def _tac_of(args):
    x = args[0] if args else None
    if x is not None and not hasattr(x, "anchor"):
        x = getattr(x, "tac", None)   # RQ1: the Commander is the first argument
    return x if x is not None and hasattr(x, "anchor") and hasattr(x, "__dict__") else None


def _heading(a, f):
    if not a or not f:
        return None
    return math.degrees(math.atan2(f[1] - a[1], f[0] - a[0]))


def _snap(tac):
    a, f, plan = getattr(tac, "anchor", None), getattr(tac, "face", None), getattr(tac, "plan", None)
    return [(float(a[0]), float(a[1])) if a else None, _heading(a, f),
            plan.get("posture") if isinstance(plan, dict) else None, getattr(tac, "phase", None)]


def _turn(h0, h1):
    """Absolute heading difference in degrees (None when one is missing)."""
    if h0 is None or h1 is None:
        return None
    return abs((h1 - h0 + 180.0) % 360.0 - 180.0)


def _dist(a, b):
    return None if a is None or b is None else math.hypot(b[0] - a[0], b[1] - a[1])


def _moved(i, x, y):
    if x is None or y is None:
        return x is not y
    if i == 0:
        return _dist(x, y) > 0.01
    if i == 1:
        return _turn(x, y) > 0.01
    return x != y


def _rebase(m, i, x, y):
    """Normal progression: the baseline follows the change x -> y of dimension i."""
    b = m["base"]
    if i == 0 and b[0] is not None and x is not None:
        b[0] = (b[0][0] + y[0] - x[0], b[0][1] + y[1] - x[1])
    elif i == 1 and b[1] is not None and x is not None:
        b[1] = b[1] + ((y - x + 180.0) % 360.0 - 180.0)
    else:
        b[i] = y


def _after(tac, m, before, seq0, name, kind):
    """After a wrapped call: name the writer of each changed dimension (innermost named writer wins)."""
    try:
        now = _snap(tac)
        m["seq"] += 1
        for i, d in enumerate(DIMS):
            if not _moved(i, before[i], now[i]):
                continue
            inner = m["rec"].get(d)
            touched = inner is not None and inner[1] > seq0 and not inner[2]
            if touched:
                continue   # an inner named writer of this call made it
            if kind == CLAUDE or (kind == NORMAL and d != "posture"):
                _rebase(m, i, before[i], now[i])
                continue
            m["rec"][d] = (name, m["seq"], kind == WEAK)
            m["last"][d] = name
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _wrap(orig, spec, kind):
    @functools.wraps(orig)
    def clt1_writer(*a, **k):
        tac = _tac_of(a)
        m = tac.__dict__.get("_clt") if tac is not None else None
        six = _six(spec, tac, a)   # ARB6: (name, st) of a resolved spot writer in live, else None
        if FRAME_MODE == "off" or ((not m or m.get("base") is None) and six is None):
            return clt1_writer._clt1_orig(*a, **k)
        if not m or m.get("base") is None:
            m = None
        try:
            before, seq0 = _snap(tac), (m["seq"] if m is not None else 0)
            pre6 = _pre6(tac, m) if six is not None else None
        except Exception as e:  # noqa: BLE001
            _err(tac, e)
            return clt1_writer._clt1_orig(*a, **k)
        r = clt1_writer._clt1_orig(*a, **k)
        if m is not None:
            if spec == "<src>":
                name = str(a[3] if len(a) > 3 else k.get("src") or "a local plan")
            else:
                name = _name(spec)
            _after(tac, m, before, seq0, name, kind)
        if six is not None:
            _call6(tac, six[0], six[1], pre6, m)
        return r
    clt1_writer._clt1_orig = orig
    clt1_writer._clt1_name = spec
    return clt1_writer


def attach(log=None):
    """Wrap the frame writers once per process (idempotent). Returns (new wrappers, missing names)."""
    if FRAME_MODE == "off":
        return 0, []
    new, missing = 0, []
    for mod, attr, spec, kind in WRITERS:
        try:
            owner = importlib.import_module(mod)
            parts = attr.split(".")
            for p in parts[:-1]:
                owner = getattr(owner, p)
            fn = owner.__dict__.get(parts[-1]) if isinstance(owner, type) else getattr(owner, parts[-1], None)
            if fn is None or not callable(fn):
                missing.append("%s.%s" % (mod, attr))
                continue
            if getattr(fn, "_clt1_orig", None) is not None:
                continue   # attached already
            setattr(owner, parts[-1], _wrap(fn, spec, kind))
            new += 1
        except Exception as e:  # noqa: BLE001
            missing.append("%s.%s (%s)" % (mod, attr, type(e).__name__))
    if log is not None and (new or missing):
        try:
            log("CLT1: %d frame writer wrappers attached%s" % (new, "; missing: " + ", ".join(missing) if missing else ""))
        except Exception:  # noqa
            pass
    return new, missing


def baseline(cmd, st):
    """Commander.collect after AV.after_plan: Claude's frame is the new baseline (levels normal and hard)."""
    if FRAME_MODE == "off" or getattr(cmd, "level", "normal") == "easy":
        return
    tac = cmd.tac
    try:
        b = _snap(tac)
        tac.__dict__["_clt"] = {"base": b, "orig": list(b), "t0": st.get("tick"), "seq": 0, "rec": {}, "last": {}, "text": None,
                                "logged": None, "tell": None, "err": False}
        if FRAME_MODE == "live" and tac.__dict__.get("_arb6"):   # ARB6: a new plan: winners and refusals start anew
            tac.__dict__["_arb6"]["won"], tac.__dict__["_arb6"]["over"] = {}, {}
            tac.__dict__["_arb6"]["said"] = set()   # the log lines of the new plan are said again
        tac.log("CLT1: baseline of plan %s: anchor %s, face %s, posture %s, phase %s" % (
            getattr(cmd, "plans", "?"), "(%.0f, %.0f)" % b[0] if b[0] else "-",
            "%.0f deg" % b[1] if b[1] is not None else "-", b[2], b[3]))
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _items(m, cur, six=None):
    """(items, signature) of the frame changes beyond the thresholds. six: ARB6 state in live (winner tails and the
    proposals not taken), None in tell (CLT1's text unchanged)."""
    items, sig = _items1(m, cur)
    if six is None:
        return items, sig
    last, won = m["last"], six.get("won") or {}
    for i, it in enumerate(items):
        w = None
        for d in ("anchor", "face", "posture"):
            if it.startswith(d):
                w = last.get(d)
        why = won.get(w) if w in won else (ARB6_WHY.get(w) if w and it.startswith("posture") else None)
        if why:
            items[i] = "%s (winner %s over Claude's plan because %s)" % (it, w, why)
    sig = list(sig)
    for name in sorted(six.get("over") or {}):
        d, t, why = six["over"][name]
        off = ("the anchor %d m off" % round(d)) if d is not None and d > FRAME_ANCHOR_M else (
            "the face %d deg off" % round(t or 0.0))
        items.append("%s proposed %s: not taken, %s" % (name, off, why))
        sig.append(("over", name))
    return items, tuple(sig)


def _items1(m, cur):
    """CLT1: (items, signature) of the frame changes beyond the thresholds."""
    base, last, orig = m["base"], m["last"], m.get("orig") or m["base"]
    who = lambda d: last.get(d) or UNKNOWN   # noqa: E731
    items, sig = [], []
    least = lambda f, i: min([v for v in (f(base[i], cur[i]), f(orig[i], cur[i])) if v is not None] or [None])  # noqa
    d = least(_dist, 0)   # the moved baseline or Claude's own frame, the nearer one (a pin against progression)
    jump = d is not None and d > FRAME_JUMP_M and cur[3] == "form" and base[3] != "form"
    if d is not None and d > FRAME_ANCHOR_M:
        items.append("anchor moved %d m by %s%s" % (round(d), who("anchor"), " (the line forms anew)" if jump else ""))
        sig.append(("anchor", who("anchor")))
    t = least(_turn, 1)
    if t is not None and t > FRAME_FACE_DEG:
        items.append("face turned %d deg by %s" % (round(t), who("face")))
        sig.append(("face", who("face")))
    if base[2] != cur[2]:
        items.append("posture %s -> %s by %s" % (base[2], cur[2], who("posture")))
        sig.append(("posture", cur[2], who("posture")))
    if base[3] != cur[3] and not jump:
        items.append("phase %s -> %s by %s" % (base[3], cur[3], who("phase")))
        sig.append(("phase", cur[3], who("phase")))
    return items, tuple(sig)


def detect(cmd, st):
    """Commander.tick right after tac.step: compare the frame with Claude's baseline, log and tell. Field ticks only."""
    if FRAME_MODE == "off":
        return
    tac = cmd.tac
    try:
        m = tac.__dict__.get("_clt")
        if not m or m.get("base") is None or not st.get("pa1_field"):
            return
        if m["t0"] is not None and st.get("tick") is not None and st["tick"] < m["t0"]:
            tac.__dict__["_clt"] = None   # a new battle on the same tactician
            return
        cur = _snap(tac)
        items, sig = _items(m, cur, tac.__dict__.get("_arb6") if FRAME_MODE == "live" else None)
        text = "; ".join(items) if items else None
        lg = m["logged"]
        if text and (lg is None or lg[0] != sig or (_dist(lg[1][0], cur[0]) or 0.0) > FRAME_ANCHOR_M
                     or (_turn(lg[1][1], cur[1]) or 0.0) > FRAME_FACE_DEG):
            tac.log("CLT1: t=%s since the plan of t=%s: %s" % (st.get("tick"), m["t0"], text))
            m["logged"] = (sig, cur)
        elif not text:
            m["logged"] = None
        if text != m["text"]:
            m["text"] = text
            AV.frame_note(tac, text)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


# ---------------------------------------------------------------------------------------------------------------
# ARB6: the frame decision (FRAME_MODE "live"). State tac._arb6, log "ARB6:". Never raises.

def _mod(name):
    return sys.modules.get(name) or importlib.import_module(name)


def _err6(tac, e):
    try:
        s = tac.__dict__.get("_arb6")
        if s is not None and s.get("err"):
            return
        if s is not None:
            s["err"] = True
        tac.log("ARB6 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def _six(spec, tac, a):
    """(name, st) of a resolved spot writer in live on a field tick, else None."""
    try:
        if FRAME_MODE != "live" or tac is None or spec == "<src>":
            return None
        name = _name(spec)
        st = a[1] if len(a) > 1 and isinstance(a[1], dict) else None
        if name not in ARB6_CLASS or not st or not _field(tac, st):
            return None
        return name, st
    except Exception:  # noqa: BLE001
        return None


def _field(tac, st):
    """A field tick: pa1_field (set late in Tactician.step) or no siege mode on (the writers run in the field path)."""
    if "pa1_field" in st:
        return bool(st["pa1_field"])
    return not (getattr(tac, "siege_on", False) or getattr(tac, "siege_att_on", False))


def _cp(x):
    return type(x)(x) if isinstance(x, (list, tuple)) else x


def _pre6(tac, m):
    return {"anchor": _cp(getattr(tac, "anchor", None)), "face": _cp(getattr(tac, "face", None)),
            "phase": getattr(tac, "phase", None), "ps": getattr(tac, "phase_since", None),
            "ss": getattr(tac, "step_since", None),
            "ao": getattr(tac, "anchor", None), "fo": getattr(tac, "face", None),   # objects: a re-write of the same spot
            "last": dict(m["last"]) if m is not None else None, "rec": dict(m["rec"]) if m is not None else None}


def _pt(x):
    return (float(x[0]), float(x[1])) if x else None


def _spot(tac):
    return _pt(getattr(tac, "anchor", None)), _pt(getattr(tac, "face", None))


def _spot_moved(p, q):
    return any((a is None) != (b is None) or (a is not None and _dist(a, b) > 0.01) for a, b in zip(p, q))


def _now(st, tac):
    t = st.get("tick") if st else None
    return t if t is not None else (getattr(tac, "tick", 0) or 0)


def _state(tac, st):
    """tac._arb6 of this battle (a tick before the last one starts a new battle)."""
    now = _now(st, tac)
    s = tac.__dict__.get("_arb6")
    if s is None or now < s.get("tick", now):
        s = {"tick": now, "hold": None, "hook": None, "early": [], "late": {}, "won": {}, "over": {}, "said": set(),
             "err": False}
        tac.__dict__["_arb6"] = s
    s["tick"] = now
    return s


def _say(tac, s, key, text):
    if key in s["said"]:
        return
    if len(s["said"]) >= ARB6_SAID_MAX:
        s["said"].clear()
    s["said"].add(key)
    tac.log("ARB6: " + text)


def _rank(name):
    cls = ARB6_CLAUDE if name == "Claude" else ARB6_CLASS.get(name)
    if cls == "builder":
        return ARB6_BUILDER
    return _mod("twai_arbclaim").CLASSES.get(cls, (0, 0))[0]


def _hold_s():
    return _mod("twai_commit").hold_for("S")   # ARB7b's S commitment (owner A5: 20 s)


def _off(m, spot):
    """(off, anchor distance, face turn) of a spot against Claude's frame (moved baseline or own frame, the nearer)."""
    base, orig = m["base"], m.get("orig") or m["base"]
    cur = [spot[0], _heading(spot[0], spot[1])]
    d = min([v for v in (_dist(base[0], cur[0]), _dist(orig[0], cur[0])) if v is not None] or [None])
    t = min([v for v in (_turn(base[1], cur[1]), _turn(orig[1], cur[1])) if v is not None] or [None])
    return (d is not None and d > FRAME_ANCHOR_M) or (t is not None and t > FRAME_FACE_DEG), d, t


def _beats(tac, s, name, spot, now):
    """(wins, why, loser, d, t): Claude's standing frame first, then the holder's commitment."""
    r, why, loser, d, t = _rank(name), None, None, None, None
    m = tac.__dict__.get("_clt")
    if FRAME_MODE == "live" and m and m.get("base") is not None:
        off, d, t = _off(m, spot)
        if off:
            if _mod("twai_whiteflag").really_lost(tac):
                why = "the battle is lost"
            elif r <= _rank("Claude"):
                return False, "your plan holds (%s over %s)" % (ARB6_CLAUDE, ARB6_CLASS[name]), "Claude's plan", d, t
            else:
                why = ARB6_WHY.get(name) or "class %s" % ARB6_CLASS[name]
            loser = "Claude's plan"
    h = s["hold"]
    if h and h[0] != name and now - h[1] < _hold_s() and r <= _rank(h[0]):
        return False, "%s holds the frame (%s, commitment %d s)" % (h[0], ARB6_CLASS[h[0]], _hold_s()), h[0], d, t
    return True, why, loser, d, t


def _revert(tac, pre, m):
    """The losing call's frame write is undone: anchor, face and the phase clocks that call set."""
    tac.anchor, tac.face = _cp(pre["anchor"]), _cp(pre["face"])
    if getattr(tac, "phase", None) != pre["phase"] or getattr(tac, "phase_since", None) != pre["ps"]:
        tac.phase, tac.phase_since = pre["phase"], pre["ps"]
    if hasattr(tac, "step_since") and tac.step_since != pre["ss"]:
        tac.step_since = pre["ss"]
    if m is not None and pre["last"] is not None:   # CLT1 names the writers of the frame that stands
        m["last"].clear()
        m["last"].update(pre["last"])
        m["rec"].clear()
        m["rec"].update(pre["rec"])


def _judge(tac, s, name, pre, spot, now, m, late):
    win, why, loser, d, t = _beats(tac, s, name, spot, now)
    if win:
        new = not s["hold"] or s["hold"][0] != name
        s["hold"] = (name, now)
        s["late"].pop(name, None)
        if loser == "Claude's plan":
            s["won"][name] = why
            _say(tac, s, ("won", name), "t=%s %s sets the frame over Claude's plan (%s)" % (now, name, why))
        elif new:
            tac.log("ARB6: t=%s %s holds the frame (%s), one write per tick" % (now, name, ARB6_CLASS[name]))
        return True
    _revert(tac, pre, m)
    if late:
        s["late"][name] = (spot, now)   # a proposal for the next tick's hook
    if loser == "Claude's plan":
        s["over"][name] = (d, t, why)
    _say(tac, s, ("lost", name, loser), "t=%s %s's frame not taken%s: %s" % (
        now, name, " (proposal for the next tick)" if late else "", why))
    return False


def _call6(tac, name, st, pre, m):
    """After a resolved writer's call: before the hook the hook decides, after it the call is decided at once."""
    try:
        s = _state(tac, st)
        now = _now(st, tac)
        spot = _spot(tac)
        if not _spot_moved((_pt(pre["anchor"]), _pt(pre["face"])), spot):
            h = s["hold"]
            if h and h[0] == name and (getattr(tac, "anchor", None) is not pre["ao"]
                                       or getattr(tac, "face", None) is not pre["fo"]):
                s["hold"] = (name, now)   # the holder writes its frame again: its commitment runs on
            return
        if s["hook"] != now:
            s["early"].append((name, pre, spot))
            return
        _judge(tac, s, name, pre, spot, now, m, True)
    except Exception as e:  # noqa: BLE001
        _err6(tac, e)


def resolve(tac, st):
    """Tactician.step right after GATHER1: the one frame write of this tick. A strict no-op without ARB6 state."""
    if FRAME_MODE != "live" or not _field(tac, st) or tac.__dict__.get("_arb6") is None:
        return
    try:
        s = _state(tac, st)
        now = _now(st, tac)
        s["hook"] = now
        m = tac.__dict__.get("_clt")
        m = m if m and m.get("base") is not None else None
        early, s["early"] = s["early"], []
        for name, pre, spot in reversed(early):   # the newest change first, only while it still stands
            if not _spot_moved(spot, _spot(tac)):
                _judge(tac, s, name, pre, spot, now, m, False)
        late, s["late"] = s["late"], {}
        for name in sorted(late, key=lambda n: (-_rank(n), n)):
            spot, t = late[name]
            if now - t > 2 or not _spot_moved(_spot(tac), spot):
                continue
            pre = _pre6(tac, m)
            if _beats(tac, s, name, spot, now)[0]:
                kind = type(tac.anchor) if isinstance(tac.anchor, (list, tuple)) else tuple
                tac.anchor = kind(spot[0])
                tac.face = kind(spot[1]) if spot[1] else tac.face
                _judge(tac, s, name, pre, spot, now, m, False)
                break
    except Exception as e:  # noqa: BLE001
        _err6(tac, e)
