"""twai_quickask.py - RQ1: a quick answer from Claude first, the full plan right after (owner wish 18.11.).

When an important occasion makes the Commander ask Claude for a full plan (battle start, enemy reinforcements, two first
line units lost, own general fallen, a C0r battle state change), a second, short-lived claude process is asked in
parallel with a tiny prompt and schema: {"focus": [enemy ids], "posture": attack|hold|delay, "note": one sentence}.
The full plan takes 10 to 45 s; the quick answer gives the rough direction meanwhile.

Applied only as an interim directive through existing soft mechanisms and only while the full ask runs:
  posture  tac.plan["posture"] (attack stays attack, hold and delay become defend: the plan schema knows only these two)
  focus    twai_startplan.state(tac)["focus"] (score bonus for hammer and missile targets, no unit lock, no PT1 task)
Both are restored when the full ask ends (answer or failure), before Tactician.set_plan reads the plan, and only if the
value is still the one RQ1 set. If the full plan comes first, the quick answer is dropped. Field-like battles only
(twai_startplan.is_field), levels normal and hard (Commander.no_claude covers easy and a failed Claude).

Hooks in twai_general2.Commander: end of request() -> on_request; top of collect() -> poll; collect() right after
the full answer thread ended -> supersede. No import of twai_tactics or twai_general2 (the backend factory imports
twai_general2 lazily). Every call runs in a daemon thread; errors give no quick answer and one log line.
"""
import math
import threading
import time
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

QUICKASK_ON = True           # RQ1 (owner wish 17.11.: every new switch on)

QUICK_MODEL = "haiku"        # quick ask model (fast)
QUICK_EFFORT = "low"         # --effort, only if the claude version has it
QUICK_TIMEOUT = 10.0         # seconds for the answer (after the process start)
LEVELS = ("normal", "hard")  # level easy has no Claude
QUICK_REASONS = ("Battle start", "Enemy reinforcements", "two units of the first line", "own general",
                 "Battle state change", "Own reinforcements")   # why prefixes that trigger a quick ask (LATE1: own)
GROUP_M = 250.0              # units closer than this (chain) form one group in the summary
FOCUS_MAX = 4                # at most this many focus ids are taken over
POSTURES = ("attack", "hold", "delay")
POSTURE_MAP = {"attack": "attack", "hold": "defend", "delay": "defend"}

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["focus", "posture", "note"],
          "properties": {"focus": {"type": "array", "items": {"type": "string"}},
                         "posture": {"type": "string", "enum": list(POSTURES)},
                         "note": {"type": "string"}}}

SYSTEM_PROMPT = """You are the commander of one army (side A) in a real-time battle of Total War: Rome II (mod Divide et
Impera). A full battle plan is being worked out right now; you give only the rough direction for the next seconds.
Answer at once with JSON: focus = up to 4 enemy unit ids to hit first (may be empty), posture = attack (go for it),
hold (keep the position) or delay (avoid a decisive fight, gain time), note = one short sentence why.
Do not think long. Distances are in metres. Strength is recruitment cost times the remaining share of men."""

BACKEND_FACTORY = None       # tests: callable(cmd) -> backend with start(), ask(text, timeout), stop()


# ---------------------------------------------------------------- summary

def _pos(u):
    return (u["x"], u["z"])


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cent(us):
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us)) if us else (0.0, 0.0)


def groups(units, gap=GROUP_M):
    """Single linkage clusters: units closer than gap to any member belong together. List of unit lists."""
    left, out = list(units), []
    while left:
        g = [left.pop(0)]
        k = 0
        while k < len(g):
            near = [u for u in left if _dist(_pos(u), _pos(g[k])) < gap]
            for u in near:
                left.remove(u)
            g += near
            k += 1
        out.append(g)
    return out


def summary(tac, st, why):
    """Compact state text: occasion, own and enemy groups with men, strength, centre distance, unit ids."""
    own = tac.own(st)
    foes = [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]
    mc = _cent(own)
    lines = ["Occasion: " + "; ".join(why), "Time %d s." % st.get("tick", 0)]
    for side, us in (("Own", own), ("Enemy", foes)):
        gs = sorted(groups(us), key=lambda g: _dist(_cent(g), mc))
        tot = sum(tac.power(u) for u in us)
        lines.append("%s army: %d units, %d men, strength %.0f, %d group(s)" % (
            side, len(us), sum(u["men"] for u in us), tot, len(gs)))
        for g in gs:
            c = _cent(g)
            lines.append("  group at %.0f m from the own centre: %d men, strength %.0f: %s" % (
                _dist(c, mc), sum(u["men"] for u in g), sum(tac.power(u) for u in g),
                ", ".join("%s %s %d" % (u["id"], u["kind"], u["men"]) for u in g)))
    return "\n".join(lines)


# ---------------------------------------------------------------- answer check

def validate(ans, st):
    """(focus ids, posture, note) of a valid answer, else None. Focus: living enemy land units only, at most FOCUS_MAX."""
    if not isinstance(ans, dict) or ans.get("posture") not in POSTURES:
        return None
    f = ans.get("focus")
    if not isinstance(f, list):
        return None
    by = st["by_id"]
    ids = []
    for i in f:
        e = by.get(i) if isinstance(i, str) else None
        if e and e["side"] == "E" and e["kind"] != "ship" and e["men"] > 0 and not e["routing"] and i not in ids:
            ids.append(i)
    note = ans.get("note")
    return ids[:FOCUS_MAX], ans["posture"], (note if isinstance(note, str) else "")[:200]


# ---------------------------------------------------------------- backend

def _backend(cmd):
    """Short-lived claude -p process like make_backend, own model, effort, schema and prompt; no diag noise."""
    if BACKEND_FACTORY is not None:
        return BACKEND_FACTORY(cmd)
    exe = getattr(cmd.backend, "exe", None)
    if not exe:
        return None
    import twai_general2 as G2
    import twai_startplan as SP
    be = G2.make_backend(QUICK_MODEL, SYSTEM_PROMPT, lambda s: None, G2.NullDiag())
    be.exe = exe
    be.schema = SCHEMA
    be.effort = QUICK_EFFORT if SP.effort_supported(exe) else None
    return be


def _kill(be):
    p = getattr(be, "proc", None)
    try:
        if p is not None and p.poll() is None:
            p.kill()
    except Exception:  # noqa
        pass
    try:
        be.stop()
    except Exception:  # noqa
        pass


def _work(cmd, box):
    be = None
    try:
        be = _backend(cmd)
        if be is None:
            box["err"] = "no claude"
            return
        be.start()
        box["t_up"] = time.time()
        box["ans"], box["err"] = be.ask(box["text"], timeout=QUICK_TIMEOUT)
        tail = getattr(be, "stderr_tail", None)
        if box["ans"] is None and tail:
            box["err"] = "%s | stderr: %s" % (box["err"], " | ".join(tail[-2:]))   # e.g. model or --effort refused
    except Exception as e:  # noqa
        box["err"] = "%s" % e
    finally:
        box["t1"] = time.time()
        if be is not None:
            _kill(be)


# ---------------------------------------------------------------- hooks

def _st(cmd):
    q = getattr(cmd, "rq1", None)
    if q is None:
        q = cmd.rq1 = {"cur": None, "err_logged": False, "n": 0}
    return q


def _log(cmd, s):
    cmd.log("RQ1: " + s)


def wanted(cmd, why):
    """True if this full request should get a quick ask in parallel."""
    import twai_startplan as SP
    return (not cmd.no_claude and getattr(cmd, "level", "normal") in LEVELS and SP.is_field(cmd.tac)
            and any(str(r).startswith(QUICK_REASONS) for r in why or []))


def on_request(cmd, st, why):
    """Hook at the end of Commander.request (the full ask thread is already running): send the quick ask."""
    q = _st(cmd)
    if q["cur"] is not None:
        _restore(cmd, q["cur"], "superseded by a new full ask")
        q["cur"] = None
    if not wanted(cmd, why) or cmd.pending is None:
        return
    box = {"t0": time.time(), "text": summary(cmd.tac, st, why), "why": list(why), "tick": st.get("tick", 0)}
    th = threading.Thread(target=_work, args=(cmd, box), daemon=True)
    th.start()
    q["n"] += 1
    q["cur"] = {"th": th, "box": box, "full": cmd.pending[1], "saved": None, "set": None, "t_app": None}
    _log(cmd, "quick ask sent (%s, tick %d): %s" % (QUICK_MODEL, box["tick"], "; ".join(why)[:160]))


def poll(cmd, st):
    """Hook at the top of Commander.collect: apply a finished quick answer while the full ask still runs."""
    q = _st(cmd)
    cur = q["cur"]
    if cur is None or cur["saved"] is not None or cur["th"].is_alive():
        return
    box = cur["box"]
    full = cmd.pending
    if full is None or full[1] is not cur["full"] or not full[0].is_alive():
        return   # the full answer is in: supersede() drops the quick one
    if box.get("ans") is None:
        if not q["err_logged"]:
            q["err_logged"] = True
            _log(cmd, "no quick answer (%s), only the full plan counts (logged once)" % box.get("err"))
        q["cur"] = None
        return
    v = validate(box["ans"], st)
    dt = box["t1"] - box["t0"]
    if v is None:
        _log(cmd, "quick answer after %.1f s discarded (bad schema): %s" % (dt, str(box["ans"])[:160]))
        q["cur"] = None
        return
    if cmd.tac.plan is None:
        return   # deployment without a running plan yet: apply on a later collect
    _apply(cmd, cur, v, dt)


def _apply(cmd, cur, v, dt):
    import twai_startplan as SP
    ids, posture, note = v
    sp = SP.state(cmd.tac)
    cur["saved"] = (cmd.tac.plan.get("posture"), list(sp["focus"]))
    cur["set"] = (POSTURE_MAP[posture], list(ids) if ids else None)
    cmd.tac.plan["posture"] = cur["set"][0]
    if ids:
        sp["focus"] = list(ids)
    cur["t_app"] = time.time()
    up = cur["box"].get("t_up")
    _log(cmd, "quick answer after %.1f s (process start %.1f s): %s, focus %s | %s" % (
        dt, (up - cur["box"]["t0"]) if up else 0.0, posture, ", ".join(ids) or "-", note))
    _log(cmd, "applied until the full plan: posture %s%s" % (cur["set"][0], ", focus " + ", ".join(ids) if ids else ""))


def _restore(cmd, cur, why):
    if cur["saved"] is None:
        _log(cmd, "quick answer dropped: %s" % why)
        return
    import twai_startplan as SP
    sp = SP.state(cmd.tac)
    plan = cmd.tac.plan or {}
    if plan.get("posture") == cur["set"][0]:
        plan["posture"] = cur["saved"][0]
    if cur["set"][1] is not None and sp["focus"] == cur["set"][1]:
        sp["focus"] = cur["saved"][1]
    _log(cmd, "quick answer superseded (%s) after %.1f s, posture %s back" % (
        why, time.time() - cur["t_app"], cur["saved"][0]))


def supersede(cmd, box=None):
    """Hook in Commander.collect right after the full ask thread ended (before set_plan): the quick directive ends,
    or a quick answer still on its way is dropped. box = the full ask's box (its "plan" tells answer or failure)."""
    q = _st(cmd)
    cur = q["cur"]
    if cur is None:
        return
    q["cur"] = None
    ok = isinstance((box or {}).get("plan"), dict)
    if cur["saved"] is None:
        _restore(cmd, cur, ("the full plan came first" if ok else "the full ask failed")
                 if cur["th"].is_alive() or cur["box"].get("ans") is not None else "full ask ended, no quick answer")
    else:
        _restore(cmd, cur, "by the full plan" if ok else "the full ask failed, tactician plan back")
