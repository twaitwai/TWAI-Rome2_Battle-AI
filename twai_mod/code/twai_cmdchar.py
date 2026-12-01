"""twai_cmdchar.py - CMD9b (Plan_CMD9.md, owner delegated 24.11.): the chariot leader commits by the sector goal.
The leader writes no groups: it bends the hammer side, the hammer pool and the hammer value in Tactician.hammer_groups
and flank_order (the hammer, FL1c, L4c and the executor's 8 s / 100 m cycle keep the last word; F5 stays off chariots).

Led units: own role chariot (json), members of the CMD1b formation "chariots", plan role hammer_left or hammer_right,
once that hammer started (tac.hammer_go). Any other rider (shock cavalry hammer, a chariot in a line, reserve or
missile role): every function returns its input.
Decision (CMD1 extension update(tac, st, board), twai_command.EXTENSIONS before twai_cmdline): the shared commit rule
twai_cmdeleph.commit(tac, st, board, "chariots") with its own hysteresis (a new sector used after CMD9_FOCUS_S, a
used one kept CMD9_KEEP_S; works with CMD9A_ON off). board["large"]["chariots"] = {"sector", "since", "units": {uid:
{"side", "target", "why"}}} (units: the hooks' records since the last update). Memory tac._cmd1["cmd9b"].
Hooks (the last tick's snapshot, at most CMD9_FRESH_S old or the SPD1 window, same board object, field, engage):
  side (hammer_groups, the flank_order call): the hammer side follows the commit sector (left -1, right +1; centre or
    none keeps the side the chariot has). A flip only when the chariot is not within CMD9B_NEAR_M of an enemy nor
    within CMD9B_TARGET_M of its assigned target, and no free enemy rider that CMD4 does not answer
    (twai_cmdcav.answers) is within CMD9B_RIDER_M of the new wait point (lat s x (half + HAMMER_SIDE), fwd
    -HAMMER_BACK). On a flip tac.assign[uid] is dropped when its target lies outside the commit sector.
  pool (flank_order pick, after B2b): no enemy pikes, hoplites, elephants or free riders. Empty: the hammer waits at
    the own spears (its own path).
  bonus (flank_order val, hammer scale: soft +40, 1 m = 0.15): commit sector +30; light target (missile or javelin
    foot, armour_ref under CMD9B_LIGHT_ARMOUR) +25; enemy of an open CMD3 request (harm_s at most CMD9_REQ_HARM_S) or
    threat of a live CMD5 loan +35; a free spear or hoplite with v_large above EL_BONUS_MAX -20 (still allowed).
Log "CMD9b: chariots commit right (break, strong 1.6)", "CMD9b: A1.12 to the right (break right, light E1.15
there)", "CMD9b: A1.12 stays left (free rider E1.2 at the right wait point)"; one line per key per CMD9B_SAY_S; one
"CMD9b error" line ever. No import of twai_tactics (sys.modules). Switch CMD9B_ON."""
import math
import sys

import twai_cmdeleph as C9A   # the shared commit rule, hysteresis and snapshot reader (no elephant module at load)
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD9B_ON = True            # owner 17.11.: new switches on
CMD9B_NEAR_M = 35.0        # no side flip with an enemy this close (in contact)
CMD9B_TARGET_M = 60.0      # no side flip this close to the assigned target (the hammer's busy distance)
CMD9B_RIDER_M = 150.0      # an unanswered free enemy rider this close to the new wait point blocks the flip
CMD9B_COMMIT_BONUS = 30.0  # hammer scale (1 m = 0.15): a target in the commit sector counts 200 m nearer
CMD9B_LIGHT_BONUS = 25.0   # missile or javelin foot, or armour_ref under CMD9B_LIGHT_ARMOUR
CMD9B_LIGHT_ARMOUR = 30    # Z18d reference scale (tactics missile groups use the same 30)
CMD9B_THREAT_BONUS = 35.0  # enemy of an open CMD3 request or threat of a live CMD5 loan
CMD9B_SPEAR_MALUS = 20.0   # a free spear or hoplite with v_large above EL_BONUS_MAX (FL1c: still allowed)
CMD9B_LOG_S = 60           # periodic commit log
CMD9B_SAY_S = 30           # one line per key per this many seconds

HAMMERS = ("hammer_left", "hammer_right")
SKIRMISH = ("missile_inf", "javelin_inf")
SIDE = {-1: "left", 1: "right"}
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _err(tac, e):
    try:
        if not tac.__dict__.get("_cmd9berr"):
            tac.__dict__["_cmd9berr"] = True
            tac.log("CMD9b error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _mem(tac, now):
    """tac._cmd1["cmd9b"] (created by update only, under CMD1)."""
    c1 = tac.__dict__.get("_cmd1")
    if not isinstance(c1, dict):
        return None
    m = c1.get("cmd9b")
    if not isinstance(m, dict) or "used" not in m or (m.get("tick") is not None and now < m["tick"]):
        m = c1["cmd9b"] = {"tick": None, "used": [None, None], "cand": None, "said": {}, "last_log": None,
                           "logged": None, "snap": None, "field": None, "units": {}, "side": {}}
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD9B_SAY_S:
        m["said"][key] = now
        tac.log("CMD9b: " + text)


# ---------------------------------------------------------------- decision (once per tick)
def _decide(tac, st, board, m, now):
    raw = C9A.commit(tac, st, board, "chariots")
    if raw is None:
        m["used"], m["cand"], m["side"] = [None, None], None, {}
        return None
    sector, _ch = C9A.hold(m, raw[0], now, lambda s: s in C9A.SECTORS and C9A.takes(tac, st, board, s, "chariots"))
    why = raw[1] if sector == raw[0] else ("kept" if sector else raw[1])
    if sector != m["logged"] or m["last_log"] is None or now - m["last_log"] >= CMD9B_LOG_S:
        m["last_log"], m["logged"] = now, sector
        tac.log("CMD9b: chariots commit %s" % ("%s (%s)" % (sector, why) if sector else "none (%s)" % why))
    large = {"sector": sector, "since": m["used"][1] if sector else None, "units": m["units"]}
    m["units"] = {}
    snap = C9A.snapshot_parts(tac, st, board)
    snap.update(tick=now, large=large, sector=sector, why=why,
                members=set(((board["formations"].get("chariots") or {}).get("members")) or ()))
    return snap


def update(tac, st, board):
    """CMD1 extension: the chariot leader's commit sector of this tick on board["large"]["chariots"]."""
    if not CMD9B_ON or not isinstance(board, dict):
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        if m is None:
            return None
        m["tick"], m["snap"] = now, None
        snap = _decide(tac, st, board, m, now)
        if snap is None:
            m["units"] = {}
            return None
        m["snap"] = snap
        board.setdefault("large", {})["chariots"] = snap["large"]
        return snap["large"]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- hooks
def _led(tac, st, u):
    """(memory, snapshot) when u is a led chariot hammer, else None."""
    x = C9A._snap(tac, st, key="cmd9b", kind="chariots")
    if x is None or u["id"] not in x[1]["members"] or tac.db.role_of(u) != "chariot":
        return None
    role = tac.roles.get(u["id"])
    if role not in HAMMERS or not (getattr(tac, "hammer_go", None) or {}).get(role):
        return None
    return x


def _light(tac, e):
    d = tac.db.get(e["type"]) or {}
    if tac.db.role_of(e) in SKIRMISH:
        return True
    a = d.get("armour_ref") if d.get("armour_ref") is not None else d.get("armour")
    return a is not None and a < CMD9B_LIGHT_ARMOUR


def _wait_point(tac, st, s):
    T = sys.modules.get("twai_tactics")
    fwd, lat = tac.axes()
    half = tac.line_halfwidth(tac.with_role(st, "line1"), tac.anchor, lat)
    k = s * (half + float(getattr(T, "HAMMER_SIDE", 60.0)))
    b = -float(getattr(T, "HAMMER_BACK", 30.0))
    return (tac.anchor[0] + lat[0] * k + fwd[0] * b, tac.anchor[1] + lat[1] * k + fwd[1] * b)


def _stay(tac, st, snap, u, want, now):
    """Why the chariot may not flip to side want now, or ""."""
    near = [e for e in tac.foes(st) if _d(u, e) < CMD9B_NEAR_M]
    if near:
        return "in contact with %s" % min(near, key=lambda e: _d(u, e))["id"]
    by = VI.by_id(tac, st)
    cur = (getattr(tac, "assign", None) or {}).get(u["id"])
    t = by.get(cur[0]) if cur else None
    if t is not None and tac.alive(t) and _d(u, t) < CMD9B_TARGET_M:
        return "on its target %s" % t["id"]
    wp = _wait_point(tac, st, want)
    CC = sys.modules.get("twai_cmdcav")
    for rid in snap["riders"]:
        e = by.get(rid)
        if e is None or e.get("men", 0) <= 0 or e.get("routing"):
            continue
        if math.hypot(e["x"] - wp[0], e["z"] - wp[1]) <= CMD9B_RIDER_M and not (CC is not None and CC.answers(tac, rid, now)):
            return "free rider %s at the %s wait point" % (rid, SIDE[want])
    return ""


def side(tac, st, u, s):
    """The hammer side (-1 left, +1 right) for chariot u: s, or the commit sector's side."""
    if not CMD9B_ON:
        return s
    try:
        x = _led(tac, st, u)
        if x is None:
            return s
        m, snap = x
        uid, now = u["id"], st["tick"]
        rec = m["side"].get(uid)
        if rec is None or rec[0] != s:   # the engine side changed (plan): start from it
            rec = m["side"][uid] = [s, s]
        c = snap["sector"]
        want = -1 if c == "left" else 1 if c == "right" else None
        why = "kept %s" % SIDE.get(rec[1], "?")
        if want is not None and want != rec[1]:
            stay = _stay(tac, st, snap, u, want, now)
            if stay:
                why = stay
                _say(tac, m, ("stay", uid, want), now, "%s stays %s (%s)" % (uid, SIDE.get(rec[1], "?"), stay))
            else:
                rec[1] = want
                a = (getattr(tac, "assign", None) or {}).get(uid)
                if a and snap["sec"].get(a[0]) != c:
                    tac.assign.pop(uid, None)
                by = VI.by_id(tac, st)
                light = next((e for e in snap["sec"] if snap["sec"][e] == c and e in by and by[e]["side"] != u["side"]
                              and tac.alive(by[e]) and _light(tac, by[e])), None)
                why = "%s %s%s" % (str(snap["why"]).split(",")[0], c, ", light %s there" % light if light else "")
                _say(tac, m, ("flip", uid, want), now, "%s to the %s (%s)" % (uid, SIDE[want], why))
        a = (getattr(tac, "assign", None) or {}).get(uid)
        m["units"][uid] = {"side": rec[1], "target": a[0] if a else None, "why": why}
        return rec[1]
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return s


def pool(tac, st, u, pl):
    """The hammer pool without enemy pikes, hoplites, elephants and free riders (may become empty)."""
    if not CMD9B_ON:
        return pl
    try:
        x = _led(tac, st, u)
        if x is None:
            return pl
        m, snap = x
        ES, EL = _mod("twai_elshock"), _mod("twai_elephant")
        riders = set(snap["riders"])
        out = [e for e in pl if not ES.is_pike(tac, e)   # owner 25.11.: chariots may take hoplites (only real pikes stay out)
               and not EL.is_elephant(tac, e) and e["id"] not in riders]
        if pl and not out:
            _say(tac, m, ("empty", u["id"]), st["tick"], "%s: only pikes, elephants or free riders, "
                 "waits at the own spears" % u["id"])
        return out
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return pl


def bonus(tac, st, u, e):
    """Extra hammer value for enemy e (commit sector, light, request or loan threat, free anti-large spear)."""
    if not CMD9B_ON:
        return 0.0
    try:
        x = _led(tac, st, u)
        if x is None:
            return 0.0
        snap, eid, v = x[1], e["id"], 0.0
        if snap["sector"] is not None and snap["sec"].get(eid) == snap["sector"]:
            v += CMD9B_COMMIT_BONUS
        if _light(tac, e):
            v += CMD9B_LIGHT_BONUS
        if eid in snap["loans"] or any(eid in en for _ru, en in snap["reqs"]):
            v += CMD9B_THREAT_BONUS
        T, EL = sys.modules.get("twai_tactics"), _mod("twai_elephant")
        d, r = tac.db.get(e["type"]) or {}, tac.db.role_of(e)
        spear = bool(d.get("spear")) or r in ("spear_inf", "pike_inf") or bool(
            getattr(sys.modules.get("twai_pikewall"), "is_hoplite", lambda *a: False)(tac, e))
        if spear and getattr(EL, "EL_BONUS_RULE_ON", True) and EL.bonus_vs_elephants(tac, e) > EL.EL_BONUS_MAX:
            reach = float(getattr(T, "CONTACT", 25.0)) * 1.4
            if not any(_d(a, e) < reach for a in tac.own(st) if a["id"] != u["id"]):
                v -= CMD9B_SPEAR_MALUS
        return v
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return 0.0
