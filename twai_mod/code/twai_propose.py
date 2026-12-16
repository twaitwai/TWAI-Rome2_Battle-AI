"""twai_propose.py - ARB5: proposal registry and job resolver (rebuild package 12; live since GOLIVE1, 05.12.2026).

Why: ARCHITECTURE_TARGET sections 2, 8, 11 (R1, R5, R6, R7) and 13, CRITIC_2 N2 and N6. Today the last module that
touches a group decides. The target lets writers propose and one resolver decide per unit and dimension. ARB5 builds
the registry, the native proposals of two families and a resolver that decides in parallel and only logs where it
would differ from today. Since GOLIVE1 ARB5_MODE is "live": the job winner of the families in ARB5_LIVE_FAM is
executed; "shadow" only logs. ARB3 (melee claims), ARB5b and ARB7b to e register their records or rules here.

Registry tac._prop = {uid: {dim: {key: record}}}, record = dict(uid, dim, value, src, level, cls, prio, urgency, why,
hold_s, pre, t, kind, effects, group, label) (TARGET 2.1). dim: job, target, move, face, gait, form, halt.
1. Native proposals (N2): `propose()` deep copies the value and the job group, tags the side-effect channels the
   family wrote for that unit with its src, never changes the caller's result. Callers: the may_leave family
   (twai_mayleave._hold: "melee stay", src ARB7a, class melee 95, level R; it decides in the NR1 gate after the
   executor, so the resolver sees it one tick late) and the rider table family (twai_ridertable: contact_out outs
   src F5 or SP2, the NIGHT2 keep under its holder, rider_rule stay or exit src CX1; same tick, F5 runs before the
   slot). In "off" nothing is recorded.
2. Executor rows (owner A6): `exec_mark` (Commander.tick after ex.step, before ZR1 empties its queue) records ZR1's
   B5 (move, R), B7 and B8 (target, U) and Z15b (target, R) as src "exec" records; they never enter the job dimension.
3. Resolver (`resolve`, Tactician.step slot after the ARB0 meter, before the ABL1 block; field only): per unit, job
   dimension. Candidates: the Tactician's final group (ARB0 group_owner, FX3 tags), live ARB1 claims at class
   ARB5_CLAIM_MIN or higher (read only; lower class holds are ARB7b commitment) and the native records in view.
   Base rules: scope (S and F set jobs, U never, R only in its REFLEX dimensions), registered family rules
   (`register`), then rank: closed reflex list in its own dimensions first (rule 4, owner A2), class priority with
   SIT1's stand-off bonus (eff_new; R5) and the A1 class audit, holder first, urgency, today's group first.
   No commitment (A5 hold_s is recorded, ARB7b applies it).
4. Shadow: the chosen job is compared with the final group (R7, one stage). After the gates (`post`, Commander.tick
   before ARB.sent) each disagreement is classed: "net fired" (a gate changed the unit's sent order, or the family net
   would: an ARB7a record of this tick, also with LAD1 rows on "log"), "same in effect" (a melee stay whose executor
   order keeps the melee) or "open". Loser records are purged from tac._prop only; their real channels are named in
   the log, never touched.
4b. Live (GOLIVE1, owner 04.12. "everything on and live"): the winner's job is executed when its family is in
   ARB5_LIVE_FAM (may_leave stays, ARB3 melee claims, the rider table's CX1 stay and exit, LURE1's strike jobs from
   twai_lure, called at the start of the slot), it has a job group, its
   premise holds this tick (unit and target alive and not routing, a melee stay still touches its enemy) and it
   differs in effect from today's group (`_same`); then the unit leaves its group for the winner's one-unit group. A
   unit without an executed winner keeps the Tactician's group. Losers' channels are purged (N2, `_drop`). ARB3's
   melee claim (renewed every tick at plan time) is the stay candidate that holds between ticks (the may_leave record
   comes from the gate one tick late).
5. Go-live (N6): `criteria()` is a pure function of the summary: net covered (every unit-tick a family net fired on
   while its proposal was in view was chosen by the resolver; missed must be 0 and covered above 0), budget (ARB0c
   p95 total at most 150 ms and at most +50 % over ARB5_BASE_MS), owner samples and owner game test (manual).
Logs "ARB5:" (samples at most once per unit per ARB5_SAY_S), "ARB5 summary", "ARB5 go-live" (Commander.close),
"ARB5 error" (once). State tac._prop, tac._arb5. Never raises. No import of twai_tactics at module level.
"""
import copy
import sys
import time

ARB5_MODE = "live"        # owner 04.12. (GOLIVE1): "off" | "shadow" | "live" (live executes the job winner)
MODES = ("off", "shadow", "live")
ARB5_LIVE_FAM = ("may_leave", "ARB3", "ridertable", "lure")   # GOLIVE1: families executed in "live" (drop one: log
#                                                                only); LURE1 05.12.: "lure" = twai_lure's strike jobs
ARB5_RIDER_LIVE_ON = True  # ARB5 fix 14.12. (owner): family "rider" (twai_arb5rider: CH1's hold against the charge it
#                            vetoes, KU1 and commitment) is live; False = no rider record, the last writer as before
ARB5_RIDER_ALL_ON = True   # ARB5 fix 15.12. (owner: the best job wins): F3, CS1, FE1, HS1 and CMD4 offer their rider group
#                            and twai_arb5rider._rule_all picks one owner per rider by twai_jobvalue.value (gain x chance -
#                            risk); False = the CH1 pair only (KU1 and commitment), the last writer otherwise
ARB5_SAME_M = 12.0        # GOLIVE1: two move jobs this close (m) are the same in effect (twai_noretreat NR_LEAVE_M)
ARB5_SAY_S = 10           # TARGET 8: a disagreement line at most once per unit per this many seconds
ARB5_SAMPLES = 12         # sample lines kept for the summary (the owner reads them in the Nachtrag)
ARB5_TOP = 6              # pairs and sources named in the summary
ARB5_CLAIM_MIN = "task"   # chosen: live ARB1 claims of this class or higher are resolver candidates
ARB5_LAG = 1              # ticks a native record stays in view (may_leave decides after the executor)
ARB5_BUDGET_MS = 150.0    # CRITIC_2 N6: p95 at most 150 ms at 40 v 40 ...
ARB5_BUDGET_UP = 1.5      # ... and at most +50 % over the baseline taken before ARB5
ARB5_BASE_MS = None       # ARB0c game baseline p95 (G-ARB0c open); None: only the 150 ms cap is checked
ARB5_OWNER_SAW = False    # go-live criterion 1: the owner has read the samples (set by the owner)
ARB5_GAME_TEST = False    # go-live criterion 4: an owner game test with the family live (set by the owner)

DIMS = ("job", "target", "move", "face", "gait", "form", "halt")
HOLD_S = {"S": 20, "F": 10, "U": 8}   # owner A5 start values; recorded as hold_s, applied by ARB7b
LEVELS = ("S", "F", "U", "R")

# Owner A1 class audit (ARCHITECTURE_TARGET 12 and 13), data read by this resolver only. twai_arbiter.OWNERS keeps
# today's classes (a new OWNERS row would change twai_arbclaim.may_take, MK1 and F5T1 answers today).
# src -> (class or "brakes" or None, level, note)
CLASS_AUDIT = {
    "CS1": ("safety", "F", "owner A1: stays class safety (60) as an F job"),
    "CMD4": ("safety", "F", "owner A1: stays class safety (60) as an F job"),
    "IR1": ("cycle", "F", "owner A1: class cycle (40); its 'IR1 round' groups are class other in OWNERS"),
    "GH6": ("brakes", "F", "owner A1: the class of the job it brakes (CMD4 and JG1: safety 60)"),
    "OS1": (None, "F", "owner A1: no class; a rule every attack job checks in the job resolver"),
}
BRAKES = {"GH6": ("CMD4", "JG1")}   # GH6 brakes these jobs; their audit class is safety (A1)
OS1_RULE = ("OS1 ran on the final groups (twai_oneside.apply before the slot); the two native families make no new "
            "attack job on an enemy another unit fights (a melee stay attacks its own contact enemy, OS1 skips units "
            "in contact; a rider exit is a move), so the rule acts with the first family that proposes attack jobs")

# Closed reflex list (owner A2, TARGET 2.3 table, LAD1 PLAN and EXEC): src -> dimensions it may set. Exit, melee and
# emergency already top the class list; rule 4 lets the lower ones win in their own dimensions.
REFLEX = {
    "WF1": ("job", "move"), "RW1": ("job", "move"), "GU1": ("job", "move"), "R2": ("job", "move"),   # exit
    "ARB7a": ("job", "target"), "ARB3": ("job", "target"),   # melee claim (A3; ARB3 claims from may_leave)
    "GE1": ("job", "move"), "GE2": ("job", "move"), "GE3": ("job", "move"), "GW2": ("job", "move"),
    "guard": ("job", "move"), "escape": ("job", "move"), "SU1": ("job", "move"), "FC2": ("job", "move"),
    "FC3": ("job", "move"), "SPG1f": ("job", "move"),   # emergency
    "CX1": ("job", "move", "gait"),   # emergency exit of a losing rider; CX1 decides whether it leaves (A2b, A4b)
    "WS1b": ("job", "move", "target", "face"), "SW1": ("job", "move", "target", "face"),   # brace
    "FA1": ("face",), "PK4": ("move",), "MS1": ("move",), "SV1": ("move", "gait"), "SV2": ("move", "gait"),
    "ESC1": ("move", "gait"), "TP1": ("target",), "Z15b": ("target", "move"),
}
# executor rows recorded from the exec mark (ZR1 queue): case -> (dimension, level)
EXEC_ROWS = {"Z15b": ("target", "R"), "B5": ("move", "R"), "B7": ("target", "U"), "B8": ("target", "U")}
# the real side-effect channels a native record may name; "live" purges a loser's entries of its own src (`_drop`)
CHANNELS = ("ex.status", "tac.notes", "_arb7a.kept", "_arb7a.said", "_f5t1.said", "_f5.out", "_cx1", "tac.arb")

_RULES = []   # registered family rules: (name, fn(tac, uid, dim, cands, now) -> cands), run after scope


from twai_unitq import mod_get as _mod


def mode():
    """The acting mode: ARB5_MODE, unknown values "off"."""
    return ARB5_MODE if ARB5_MODE in MODES else "off"


def on(st):
    """ARB5 runs this tick: mode not "off" and a field battle (PA1 mark of Tactician.step)."""
    return mode() != "off" and bool(st and st.get("pa1_field"))


def register(name, fn):
    """A family rule for the resolver (ARB7b to e): fn(tac, uid, dim, cands, now) returns the candidate list."""
    unregister(name)
    _RULES.append((name, fn))


def unregister(name):
    _RULES[:] = [r for r in _RULES if r[0] != name]


from twai_unitq import log as _log


def _new_meta(now):
    return {"tick": now, "slot": None, "hold": {}, "view": {}, "chosen": {}, "pend": {}, "exec": {}, "said": {},
            "err": False, "done": {}, "n": {"units": 0, "agree": 0, "disagree": 0, "net": 0, "same": 0, "open": 0,
                                            "covered": 0, "missed": 0, "lag": 0, "purged": 0, "committed": 0,
                                            "executed": 0, "dropped": 0},
            "pairs": {}, "props": {}, "execn": {}, "fx": {}, "samples": [], "ms": []}


def _meta(tac, now):
    m = tac.__dict__.get("_arb5")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        r = tac.__dict__.get("_prop") if m is None else None   # ARB3: the claims written before ARB5's first call
        m = tac.__dict__["_arb5"] = _new_meta(now)
        tac.__dict__["_prop"] = {u: {"claim": d["claim"]} for u, d in (r or {}).items() if d.get("claim")}
    m["tick"] = now
    return m


def registry(tac):
    """tac._prop (created on first use)."""
    r = tac.__dict__.get("_prop")
    if r is None:
        r = tac.__dict__["_prop"] = {}
    return r


def _err(tac, where, e):
    m = tac.__dict__.get("_arb5") or {}
    if not m.get("err"):
        m["err"] = True
        _log(tac, "ARB5 error: %s %s: %s (orders unchanged)" % (where, type(e).__name__, e))


# ---------------------------------------------------------------- class, level, rank

def cls_of(src, gname=None):
    """(class, priority, level) of a writer for the resolver: the A1 audit first, then OWNERS (twai_arbclaim's
    module table, else the group name), class priorities of twai_arbclaim.CLASSES."""
    ACL, ARB = _mod("twai_arbclaim"), _mod("twai_arbiter")
    a = CLASS_AUDIT.get(src)
    if a is not None and a[0] == "brakes":
        cls = "safety"
    elif a is not None and a[0]:
        cls = a[0]
    elif src in ACL._SRC_CLS:
        cls = ACL._SRC_CLS[src]
    elif src in ACL.CLASSES:
        cls = src
    else:
        cls = ARB.owner_of(gname)[1] if gname else "other"
    prio = ACL.CLASSES.get(cls, ACL.OTHER)[0]
    lv = (a[1] if a is not None else None) or ARB.level_of(src) or (ARB.level_of(gname) if gname else None) or "F"
    return cls, prio, lv


def _job_group(uid, value, label):
    """The group a job proposal would execute (deep copied by propose)."""
    v = value if isinstance(value, (tuple, list)) else ()
    name = "%s %s" % (label or "ARB5 job", uid)
    if v and v[0] == "attack" and len(v) > 1:
        return {"name": name, "units": [uid], "task": "attack", "target": v[1], "melee": True}
    if v and v[0] == "move" and len(v) > 2:
        return {"name": name, "units": [uid], "task": "move", "to": [float(v[1]), float(v[2])], "run": True}
    return None


def propose(tac, uid, dim, value, src, cls=None, level=None, why="", urgency=0.0, hold_s=None, pre=(), effects=(),
            group=None, label=None, now=None):
    """Native proposal of a family (N2): one record per unit, dimension and src in tac._prop. value and group are
    deep copied; effects names the side-effect channels the family wrote for this unit, tagged with src. Returns the
    record, None in "off" or on an error. Never changes the caller's result."""
    if ARB5_MODE == "off" or mode() == "off" or tac is None or uid is None:
        return None
    try:
        now = getattr(tac, "tick", None) if now is None else now
        m = _meta(tac, now)   # first: a new battle empties tac._prop
        c, p, lv = cls_of(src)
        if cls is not None:
            c, p = cls, _mod("twai_arbclaim").CLASSES.get(cls, _mod("twai_arbclaim").OTHER)[0]
        lv = level or lv
        val = copy.deepcopy(value)
        grp = copy.deepcopy(group) if group is not None else (_job_group(uid, val, label) if dim == "job" else None)
        rec = {"uid": uid, "dim": dim, "value": val, "src": src, "level": lv, "cls": c, "prio": p,
               "urgency": float(urgency or 0.0), "why": why or "",
               "hold_s": HOLD_S.get(lv) if hold_s is None else hold_s,
               "pre": tuple(pre or ()), "t": now, "kind": "native", "effects": tuple((src, ch) for ch in effects or ()),
               "group": grp, "label": label or str(val)}
        registry(tac).setdefault(uid, {}).setdefault(dim, {})[src] = rec
        m["props"][src] = m["props"].get(src, 0) + 1
        return rec
    except Exception as e:  # noqa: BLE001
        _err(tac, "propose", e)
        return None


def _scope(cand, dim):
    """Rule 2: S and F set jobs; U never; R only in its declared dimensions (REFLEX), else job and move."""
    lv = cand["level"]
    if dim == "job" and lv == "U":
        return False
    if lv == "R":
        return dim in REFLEX.get(cand["src"], ("job", "move"))
    return True


def _rank(tac, uid, dim, c, hold):
    """Sort key: reflex in its own dimension (rule 4), effective class priority (R5: SIT1 stand-off bonus), holder
    first, urgency, today's final group first (fixed order)."""
    eff = c["prio"]
    try:
        eff = _mod("twai_situation").eff_new(tac, uid, c["cls"], c["prio"])   # pure: SIT1 stand-off bonus
    except Exception:  # noqa: BLE001
        pass
    reflex = 1 if dim in REFLEX.get(c["src"], ()) else 0
    return (reflex, eff, 1 if hold == c["src"] else 0, c.get("urgency") or 0.0, -c["order"])


def decide(tac, uid, dim, cands, now, hold=None):
    """The resolver for one unit and dimension: scope, family rules, rank. Returns the winner or None."""
    cs = [c for c in cands if _scope(c, dim)]
    for _name, fn in list(_RULES):
        cs = fn(tac, uid, dim, cs, now) or []
    if not cs:
        return None
    B = _mod("twai_arb5b")
    if B.active(cs):   # ARB5b (own switch ARB5B_ON): with a special task or rescue claim the commander's goal ranks
        return B.choose(tac, uid, dim, cs, now, lambda c: _rank(tac, uid, dim, c, hold))
    return max(cs, key=lambda c: _rank(tac, uid, dim, c, hold))


# ---------------------------------------------------------------- the slot

def _cand(tac, uid, kind, src, gname, label, order, cls=None):
    c, p, lv = cls_of(src, gname)
    if cls is not None:
        c, p = cls, _mod("twai_arbclaim").CLASSES.get(cls, _mod("twai_arbclaim").OTHER)[0]
    return {"uid": uid, "dim": "job", "src": src, "cls": c, "prio": p, "level": lv, "kind": kind, "label": label,
            "order": order, "urgency": 0.0, "value": gname, "t": getattr(tac, "tick", None), "effects": ()}


def _prune(reg, now):
    for uid in list(reg):
        d = reg[uid]
        for dim in list(d):
            if dim == "claim":   # ARB3: the ARB1 and melee claims (twai_meleeclaim) keep their own life
                continue
            for k in [k for k, r in d[dim].items() if r.get("t") is None or r["t"] < now - ARB5_LAG or r["t"] > now]:
                d[dim].pop(k, None)
            if not d[dim]:
                d.pop(dim, None)
        if not d:
            reg.pop(uid, None)


def resolve(tac, st, groups, foes):
    """Tactician.step slot (after the ARB0 meter, before the ABL1 block): the job resolver. Shadow logs only; live
    (GOLIVE1) executes the winner's job where `_verdict` allows it. Never raises."""
    if not on(st):
        return
    t0 = time.perf_counter()
    _mod("twai_commit").apply(tac, st, groups, foes)   # ARB7b: commitment on the final groups (own mode, never raises)
    _mod("twai_gaitrule").apply(tac, st, groups, foes)   # ARB7e: pace policy of the phase (own mode, never raises)
    _mod("twai_lure").apply(tac, st, groups, foes)   # LURE1: lured chaser strike proposals (live only, never raises)
    try:
        _resolve(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, "resolve", e)
    m = tac.__dict__.get("_arb5")
    if m is not None:
        m["ms_slot"] = (time.perf_counter() - t0) * 1000.0


def fam(c):
    """The proposing family of a candidate (ARB5_LIVE_FAM names), None for today's group and ARB1 claims."""
    if c is None:
        return None
    if c.get("cau") is not None:   # CAU1 (W2.3): a caution offer (only exists with CAU1_ON)
        return "caution"
    if c.get("src") == "ARB7a":
        return "may_leave"
    if c.get("src") == "ARB3":
        return "ARB3"
    if c.get("src") == "LURE1" and c.get("kind") == "native":   # LURE1: twai_lure's strike job
        return "lure"
    if c.get("rdr") is not None and ARB5_RIDER_LIVE_ON:   # ARB5 fix 14.12.: a twai_arb5rider record
        return "rider"
    if c.get("kind") == "native" and (c.get("src") in ("F5", "CX1") or (c.get("value") or ("",))[0] == "keep"):
        return "ridertable"
    return None


def _live_fam():
    """ARB5_LIVE_FAM, plus the caution family while CAU1 is on (W2.3), plus "rider" while ARB5_RIDER_LIVE_ON."""
    fams = ARB5_LIVE_FAM + (("rider",) if ARB5_RIDER_LIVE_ON else ())
    return fams + ("caution",) if _mod("twai_caution").CAU1_ON else fams


def _claim3(tac, st, uid, now):
    """GOLIVE1: ARB3's live melee claim of uid as a job candidate (melee 95, level R): attack the contact enemy with
    the most men (twai_mayleave._hold's pick). The claim is renewed every tick at plan time, so the stay holds between
    ticks (the may_leave record comes from the gate one tick late). None without a claim."""
    MCL = sys.modules.get("twai_meleeclaim")
    if MCL is None or not getattr(MCL, "ARB3_ON", False):
        return None
    c = MCL.melee_claim(tac, uid, now)
    if not c:
        return None
    by = st.get("by_id") or {}
    alive = [by[e] for e in c.get("with") or () if e in by and (by[e].get("men") or 0) > 0
             and not by[e].get("routing")]
    if not alive:
        return None
    t = max(alive, key=lambda e: (e.get("men") or 0, e["id"]))
    val, label = ("attack", t["id"], "melee"), "melee stay %s" % t["id"]
    return {"uid": uid, "dim": "job", "src": "ARB3", "cls": "melee", "prio": c.get("prio") or 95, "level": "R",
            "kind": "claim3", "label": label, "order": 2, "urgency": 0.0, "value": val, "t": now, "effects": (),
            "group": _job_group(uid, val, label), "why": c.get("why") or ""}


def _resolve(tac, st, groups, foes=None):
    now = st["tick"]
    m = _meta(tac, now)
    reg = registry(tac)
    _prune(reg, now)
    _mod("twai_arb5rider").begin(tac, st, foes)   # ARB5 fix 15.12.: the rider owner reads this tick's state
    ARB, ACL = _mod("twai_arbiter"), _mod("twai_arbclaim")
    m["slot"], m["view"], m["chosen"], m["pend"], m["done"] = now, {}, {}, {}, {}
    m["_free"] = m["_ctx"] = None   # GOLIVE1: this tick's NRF1 free set and may_leave context, built on first use
    final = {}
    for g in groups or ():
        for uid in g.get("units") or ():
            final.setdefault(uid, g)
    claims = tac.__dict__.get("arb") or {}
    cmin = ACL.CLASSES[ARB5_CLAIM_MIN][0]
    uids = set(final) | {u for u, d in reg.items() if d.get("job")}
    hold = m["hold"]
    for uid in sorted(uids):
        g = final.get(uid)
        nat = [r for r in ((reg.get(uid) or {}).get("job") or {}).values() if r.get("value") is not None]
        if g is None and not nat:
            continue
        m["n"]["units"] += 1
        own = ARB.group_owner(g)[0] if g is not None else None
        c = claims.get(uid)
        if c is not None and (own is None or c.get("src") == own or (c.get("prio") or 0) < cmin
                              or c.get("why") == g.get("name") or not ACL._live(c, now)):
            c = None   # no claim candidate: none, today's writer, below ARB5_CLAIM_MIN, the same job (CX1 "F5 out")
        c3 = _claim3(tac, st, uid, now) if g is not None else None
        if not nat and c is None and c3 is None:   # today's group alone: nothing to resolve (fast path)
            m["n"]["agree"] += 1
            hold[uid] = own
            continue
        cands, fin = [], None
        if g is not None:
            fin = _cand(tac, uid, "final", own, g.get("name"), str(g.get("name")), 0,
                        None if own in CLASS_AUDIT else ARB.owner_of(g.get("name"))[1])
            fin["group"] = g
            cands.append(fin)
        if c is not None:
            cands.append(_cand(tac, uid, "claim", c.get("src"), None, "%s claim (%s)" % (c.get("src"), c.get("why")),
                               2, c.get("cls")))
            _mod("twai_arb5b").job(tac, st, foes, uid, cands[-1], now)   # ARB5b: the writer's job group of this tick
        if c3 is not None:
            cands.append(c3)
            m["view"].setdefault(uid, {})["ARB3"] = c3
        if nat:
            m["view"].setdefault(uid, {}).update({r["src"]: r for r in nat})
            cands += [dict(r, order=1) for r in nat]
        win = decide(tac, uid, "job", cands, now, hold.get(uid))
        if win is None:
            m["n"]["agree"] += 1
            continue
        m["chosen"][uid] = win
        hold[uid] = win["src"]
        losers = [r for r in nat if r is not None and r["src"] != win["src"]]
        _purge(tac, m, reg, uid, losers, groups, win)
        if fin is not None and (win is fin or win["src"] == fin["src"]):
            m["n"]["agree"] += 1
            continue
        try:
            why = _verdict(tac, st, m, uid, win, fin, groups, foes)
        except Exception as e:  # noqa: BLE001
            _err(tac, "verdict", e)
            why = "error (today's group stays)"
        m["done"][uid] = why or ("executed" if mode() == "live" else "would execute")
        if why == "same in effect":   # today's group already gives the winner's job: no disagreement
            m["n"]["agree"] += 1
            continue
        if why is None and mode() == "live":
            _execute(tac, m, uid, win, groups, losers)
        m["pend"][uid] = (win, fin)
    for uid in [u for u in hold if u not in uids]:
        hold.pop(uid, None)
    m["_free"] = m["_ctx"] = None
    _mod("twai_arb5rider").finish(tac, st, groups)   # ARB5 fix 15.12.b: the riders' final charges for next tick's zone


def _purge(tac, m, reg, uid, losers, groups, win):
    """N2: losers leave tac._prop; their real channels are named (shadow); live drops them (`_drop`)."""
    d = (reg.get(uid) or {}).get("job") or {}
    for r in losers:
        if d.pop(r["src"], None) is not None:
            m["n"]["purged"] += 1
            for _src, ch in r.get("effects") or ():
                m["fx"][ch] = m["fx"].get(ch, 0) + 1


from twai_unitq import alive as _alive


def _same(st, uid, win, fin, near_ids):
    """True when today's group gives uid the winner's job in effect: an attack on the same or a contact enemy, or
    (melee stay) an order that does not leave the melee (twai_noretreat.leaving), or a move within ARB5_SAME_M."""
    g = (fin or {}).get("group")
    if g is None:
        return False
    o = _mod("twai_meleeclaim")._job_order(g, uid)
    if not o or o[0] is None:
        return False
    v = win.get("value") or ()
    if v[0] == "attack":
        if o[0] == "attack":
            return o[1] == v[1] or o[1] in near_ids
        u = (st.get("by_id") or {}).get(uid)
        return u is not None and near_ids and not _mod("twai_noretreat").leaving(o, u, near_ids)
    if v[0] == "move" and o[0] in ("move", "halt", "zone", "defend") and len(o) > 2 and o[1] is not None:
        return ((float(o[1]) - float(v[1])) ** 2 + (float(o[2]) - float(v[2])) ** 2) ** 0.5 <= ARB5_SAME_M
    return False


def _premise(st, uid, win, foes):
    """None when the winner's job can run this tick, else why not (a broken job is never executed)."""
    by = st.get("by_id") or {}
    u = by.get(uid)
    if not _alive(u):
        return "unit gone or routing"
    v = win.get("value") or ()
    if v[0] == "attack":
        t = by.get(v[1])
        if not _alive(t):
            return "target %s gone or routing" % v[1]
        if len(v) > 2 and v[2] == "melee" and t["id"] not in {e["id"] for e in _mod("twai_noretreat").touching(
                u, [e for e in foes or () if _alive(e)])}:
            return "melee with %s over" % v[1]
    elif v[0] == "move":
        try:
            float(v[1]), float(v[2])
        except (TypeError, ValueError, IndexError):
            return "no point"
    return None


def _stay_exit(tac, st, m, uid, foes, groups):
    """GOLIVE1: a melee stay (may_leave record of last tick, ARB3 claim of last tick's plan) is checked again now:
    the full NRF1 free set of this tick (EL4, LH1c and ALN1 included) and may_leave's plan-time verdict
    (twai_meleeclaim.exit_of, no side effects). Why the unit may leave, or None when it stays."""
    NR, MCL = _mod("twai_noretreat"), _mod("twai_meleeclaim")
    now = st["tick"]
    if m.get("_free") is None:
        m["_free"] = NR.free_set(tac, st, now)
    if uid in m["_free"]:
        return "ordered exit (NRF1 free set)"
    by = st.get("by_id") or {}
    u = by.get(uid)
    fs = [e for e in foes or () if e.get("side") == "E" and e.get("kind") != "ship" and _alive(e)]
    if m.get("_ctx") is None:
        own = [x for x in st.get("units") or () if x.get("side") == "A" and x.get("kind") != "ship" and _alive(x)]
        m["_ctx"] = MCL._ctx(tac, st, own, fs, groups, now)
    ex, why = MCL.exit_of(m["_ctx"], u, NR.touching(u, fs))
    return ("may_leave exit (%s)" % why) if ex else None


def _verdict(tac, st, m, uid, win, fin, groups, foes):
    """GOLIVE1: None when the winner's job is to be executed for uid, else why today's group stays ("same in effect"
    first: today's group already gives it)."""
    if fin is None:
        return "no group today (the Tactician left the unit out)"
    v = win.get("value") or ()
    near = set()
    if v and v[0] == "attack":
        u = (st.get("by_id") or {}).get(uid)
        if u is not None:
            near = {e["id"] for e in _mod("twai_noretreat").touching(u, [e for e in foes or () if _alive(e)])}
    if v and _same(st, uid, win, fin, near):
        return "same in effect"
    b5 = _mod("twai_arb5b").live(win)   # ARB5b (own switch): special task and rescue claims are a live family
    if fam(win) not in _live_fam() and not b5:
        return "family %s not live" % (fam(win) or win.get("kind"))
    if not win.get("group"):
        return "no job group (%s)" % win.get("label")
    why = _premise(st, uid, win, foes)
    if why:
        return why
    if b5:   # ARB5b: a special task asks the unit's leader first
        return _mod("twai_arb5b").verdict(tac, st, uid, win, st["tick"])
    if fam(win) in ("may_leave", "ARB3"):
        return _stay_exit(tac, st, m, uid, foes, groups)
    return None


def _execute(tac, m, uid, win, groups, losers):
    """GOLIVE1: the winner's one-unit group copy replaces uid's place in today's groups; the losers' channels go."""
    keep = []
    for g in groups:
        if uid in (g.get("units") or ()):
            g = dict(g, units=[x for x in g["units"] if x != uid])
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
        if g.get("units"):
            keep.append(g)
    ng = copy.deepcopy(win["group"])
    ng["units"] = [uid]
    if ng.get("positions"):
        ng["positions"] = [p for p in ng["positions"] if p.get("unit") == uid]
    home = [i for i, g in enumerate(keep) if g.get("name") == ng.get("name")]
    if home:   # the winner's group still runs (a NIGHT2 keep of its holder): uid joins it, no second group of that name
        g = keep[home[0]]
        keep[home[0]] = dict(g, units=list(g["units"]) + [uid], **(
            {"positions": list(g.get("positions") or []) + ng["positions"]} if ng.get("positions") else {}))
    else:
        keep.append(ng)
    groups[:] = keep
    m["n"]["committed"] += 1
    _drop(tac, m, uid, win, losers)


def _drop(tac, m, uid, win, losers):
    """N2 live: a loser's channels for uid are dropped where the loser wrote them (its own src), except a memory the
    winner names too (a CX1 exit lives in F5's out memory; notes and ARB1 claims carry their writer and are judged by
    it); display and log-once memories (ex.status, _arb7a.said, _f5t1.said) stay named only."""
    mine = {ch for _s, ch in win.get("effects") or ()} - {"tac.notes", "tac.arb"}   # the winner's own job lives there
    for r in losers:
        src = r.get("src")
        for _s, ch in r.get("effects") or ():
            if ch in mine:
                continue
            try:
                hit = False
                if ch == "tac.notes":
                    n = (getattr(tac, "notes", None) or {}).get(uid)
                    if n is not None and not str(n).startswith(str(win.get("src"))):
                        tac.notes.pop(uid, None)
                        hit = True
                elif ch == "_f5.out" and src in ("F5", "CX1"):
                    hit = ((tac.__dict__.get("_f5") or {}).get("out") or {}).pop(uid, None) is not None
                elif ch == "_cx1" and src == "CX1":
                    hit = ((tac.__dict__.get("_cx1") or {}).get("ep") or {}).pop(uid, None) is not None
                elif ch == "_arb7a.kept" and src == "ARB7a":
                    hit = ((tac.__dict__.get("_arb7a") or {}).get("kept") or {}).pop(uid, None) is not None
                elif ch == "tac.arb":
                    ACL = _mod("twai_arbclaim")
                    c = ACL.claim_of(tac, uid)
                    if c is not None and c.get("src") == src:
                        hit = ACL.release(tac, uid)
                if hit:
                    m["n"]["dropped"] += 1
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- executor mark and post stage

def exec_mark(tac, ex, st, orders):
    """Commander.tick after ex.step, before ZR1 empties its queue: the executor rows (ZR1's B5, B7, B8, Z15b) as
    src "exec" records, and the executor's orders for the post stage. Never raises."""
    if not on(st) or tac is None:
        return
    try:
        now = st.get("tick")
        m = _meta(tac, now)
        m["exec"] = dict(orders or {})
        q = (getattr(ex, "__dict__", None) or {}).get("_zr1q")
        ev = q.get("ev") if q is not None and q.get("tick") == now else None
        if not ev:
            return
        reg = registry(tac)
        for (uid, case), (row, foe, _radius) in ev.items():
            dim, lv = EXEC_ROWS.get(case, ("move", "U"))
            reg.setdefault(uid, {}).setdefault(dim, {})["exec:" + case] = {
                "uid": uid, "dim": dim, "value": (row, foe), "src": "exec", "level": lv, "cls": None, "prio": 0,
                "urgency": 0.0, "why": "%s %s%s" % (case, row, (" " + str(foe)) if foe else ""), "hold_s": 0,
                "pre": (), "t": now, "kind": "exec", "effects": (), "group": None, "label": "%s %s" % (case, row)}
            m["execn"][case] = m["execn"].get(case, 0) + 1
    except Exception as e:  # noqa: BLE001
        _err(tac, "exec_mark", e)


def post(tac, ex, st, orders):
    """Commander.tick after the gate chain, before ARB.sent: classes this tick's disagreements (net fired, same in
    effect, open), the family net check of N6 and the rate-limited sample lines. Never raises."""
    if not on(st) or tac is None:
        return
    t0 = time.perf_counter()
    try:
        _post(tac, st, orders or {})
    except Exception as e:  # noqa: BLE001
        _err(tac, "post", e)
    m = tac.__dict__.get("_arb5")
    if m is not None:
        m["ms"].append(m.pop("ms_slot", 0.0) + (time.perf_counter() - t0) * 1000.0)


def _keeps(st, uid, o, rec):
    """A melee stay record agrees in effect with the executor order o: no order, or one that does not leave the
    stay's enemy (twai_noretreat.leaving, NR_LEAVE_M)."""
    if not o or o[0] == "keep":
        return True
    v = rec.get("value") or ()
    u = (st.get("by_id") or {}).get(uid)
    if u is None or len(v) < 2:
        return False
    try:
        return not _mod("twai_noretreat").leaving(o, u, {v[1]})
    except Exception:  # noqa: BLE001
        return False


def _post(tac, st, orders):
    now = st.get("tick")
    m = _meta(tac, now)
    if m.get("slot") != now:
        return
    reg = registry(tac)
    gates = (tac.__dict__.get("_arb0b") or {}).get("gates") or {}
    ex0 = m.get("exec") or {}
    fired = {uid for uid, d in reg.items() for r in ((d.get("job") or {}).values())
             if r.get("src") == "ARB7a" and r.get("t") == now}   # the family net held it now (or would, "log" rows)
    live = mode() == "live"
    done = m.get("done") or {}
    for uid in sorted(fired):
        v = m["view"].get(uid) or {}
        if "ARB7a" not in v and "ARB3" not in v:
            m["n"]["lag"] += 1   # first tick of the episode: no stay proposal or melee claim before the executor
            continue
        w = m["chosen"].get(uid)
        if w is not None and w.get("src") in ("ARB7a", "ARB3") and (not live or done.get(uid) == "executed"):
            m["n"]["covered"] += 1
        else:
            m["n"]["missed"] += 1
            _sample(tac, m, uid, now, "ARB5: t=%s %s missed: the ARB7a net holds it but the resolver chose %s%s" % (
                now, uid, _desc(w) if w is not None else "today's group",
                (" (live: %s)" % done[uid]) if uid in done else ""))
    if live:   # GOLIVE1: a melee stay executed at plan time that the net no longer needed to hold
        for uid, d in sorted(done.items()):
            if d == "executed" and uid not in fired and fam(m["chosen"].get(uid)) in ("may_leave", "ARB3"):
                m["n"]["covered"] += 1
    for uid, (win, fin) in sorted(m["pend"].items()):
        m["n"]["disagree"] += 1
        k = "%s->%s" % (fin["src"] if fin else "none", win["src"])
        m["pairs"][k] = m["pairs"].get(k, 0) + 1
        o0, o1 = ex0.get(uid), orders.get(uid)
        gs = list(gates.get(uid) or ())
        if live and done.get(uid) == "executed":
            m["n"]["executed"] += 1
            ex_rows = [r["label"] for d in (reg.get(uid) or {}).values() for r in d.values()
                       if r.get("kind") == "exec" and r.get("t") == now]
            _sample(tac, m, uid, now, "ARB5: t=%s %s job '%s' (%s), resolver '%s' (%s): executed (live)%s" % (
                now, uid, fin["label"] if fin else "none", _desc(fin, False) if fin else "-", win["label"],
                _desc(win), (" [exec %s]" % ", ".join(sorted(ex_rows))) if ex_rows else ""))
            continue
        if o0 != o1 or uid in fired:
            cat, how = "net", "net %s fired" % (", ".join(gs) if gs else ("ARB7a (NR1 row)" if uid in fired else "?"))
        elif (win.get("value") or ("",))[0] == "attack" and _keeps(st, uid, o0, win):   # a melee stay (ARB7a, CX1)
            cat, how = "same", "the executor order keeps the melee (same in effect)"
        else:
            cat, how = "open", "no net fired (open)"
        m["n"][cat] += 1
        if cat == "same":   # counted, no sample line (the stay already holds)
            continue
        ex_rows = [r["label"] for d in (reg.get(uid) or {}).values() for r in d.values()
                   if r.get("kind") == "exec" and r.get("t") == now]
        _sample(tac, m, uid, now, "ARB5: t=%s %s job '%s' (%s), resolver '%s' (%s): %s%s%s" % (
            now, uid, fin["label"] if fin else "none", _desc(fin, False) if fin else "-", win["label"], _desc(win),
            how, (" [exec %s]" % ", ".join(sorted(ex_rows))) if ex_rows else "",
            (" (live would execute it)" if done.get(uid) == "would execute" else
             (" (today's group stays: %s)" % done[uid]) if uid in done else "")))


def _desc(c, lag=True):
    if c is None:
        return "-"
    s = "%s %s %s %d" % (c["src"], c["level"], c["cls"], c["prio"])
    if lag and c.get("kind") == "native" and c.get("src") == "ARB7a":
        s += ", decided last tick"
    if c.get("kind") == "native" and c.get("effects"):
        s += "; effects %s" % ", ".join(ch for _s, ch in c["effects"])
    return s


def _sample(tac, m, uid, now, text):
    last = m["said"].get(uid)
    if last is not None and now is not None and now - last < ARB5_SAY_S:
        return
    m["said"][uid] = now
    if len(m["samples"]) < ARB5_SAMPLES:
        m["samples"].append(text)
    _log(tac, text)


# ---------------------------------------------------------------- summary and go-live criteria

def _p95(xs):
    try:
        return float(_mod("twai_arbiter").p95(xs))
    except Exception:  # noqa: BLE001
        xs = sorted(xs)
        return xs[max(0, int(0.95 * len(xs) + 0.999) - 1)] if xs else 0.0


def stats(tac):
    """The shadow numbers of this battle (dict) for summary() and criteria(); None before the first field tick."""
    m = tac.__dict__.get("_arb5")
    if not m:
        return None
    tot = ((tac.__dict__.get("_arb0c") or {}).get("ms") or {}).get("total") or []
    return dict(m["n"], pairs=dict(m["pairs"]), props=dict(m["props"]), execn=dict(m["execn"]), fx=dict(m["fx"]),
                samples=list(m["samples"]), tick=m.get("tick"), arb5_p95=_p95(m["ms"]) if m["ms"] else 0.0,
                total_p95=_p95(tot) if tot else None, ticks=len(m["ms"]))


def criteria(s, baseline_ms=None, budget_ms=None, owner_saw=None, game_test=None):
    """Go-live criteria of one family run (N6), pure: {"ready": bool, "rows": [(name, ok, detail)]}; ok None means
    the owner decides (manual criteria)."""
    budget_ms = ARB5_BUDGET_MS if budget_ms is None else budget_ms
    baseline_ms = ARB5_BASE_MS if baseline_ms is None else baseline_ms
    owner_saw = ARB5_OWNER_SAW if owner_saw is None else owner_saw
    game_test = ARB5_GAME_TEST if game_test is None else game_test
    s = s or {}
    rows = []
    cov, mis, lag = s.get("covered", 0), s.get("missed", 0), s.get("lag", 0)
    rows.append(("net covered", mis == 0 and cov > 0, "covered %d, missed %d, one tick late %d%s" % (
        cov, mis, lag, "; no evidence: no family net fired in this battle" if cov == 0 and mis == 0 else "")))
    p = s.get("total_p95")
    if p is None:
        rows.append(("budget", False, "no ARB0c step times"))
    else:
        ok = p <= budget_ms and (not baseline_ms or p <= ARB5_BUDGET_UP * baseline_ms)
        rows.append(("budget", ok, "p95 total %.0f ms (cap %.0f%s), ARB5 own p95 %.1f ms" % (
            p, budget_ms, ", +50 %% over %.0f" % baseline_ms if baseline_ms else ", baseline open",
            s.get("arb5_p95") or 0.0)))
    rows.append(("open disagreements", None, "%d of %d (the owner reads the samples)" % (
        s.get("open", 0), s.get("disagree", 0))))
    rows.append(("owner samples", bool(owner_saw) or None, "read" if owner_saw else "open"))
    rows.append(("owner game test", bool(game_test) or None, "done" if game_test else "open"))
    ready = all(ok for _n, ok, _d in rows if ok is not None) and all(ok for n, ok, _d in rows
                                                                    if n in ("owner samples", "owner game test"))
    return {"ready": bool(ready), "rows": rows}


def summary(tac):
    """Commander.close: one summary line and one go-live line (field battles with ARB5 on). Never raises."""
    try:
        if mode() == "off" or tac is None:
            return
        s = stats(tac)
        if not s or not s.get("units"):
            return
        top = sorted(s["pairs"].items(), key=lambda kv: (-kv[1], kv[0]))[:ARB5_TOP]
        _log(tac, "ARB5 summary t=%s (%s): %d unit ticks, agree %d, disagree %d (executed %d, net fired %d, same in "
             "effect %d, open %d)%s; native proposals %s; losers purged %d (%s%s); exec rows %s" % (
                 s["tick"], mode(), s["units"], s["agree"], s["disagree"], s.get("executed", 0), s["net"], s["same"],
                 s["open"], ("; pairs " + ", ".join("%s x%d" % kv for kv in top)) if top else "",
                 ", ".join("%s %d" % kv for kv in sorted(s["props"].items())) or "none", s["purged"],
                 ("channels dropped %d" % s.get("dropped", 0)) if mode() == "live" else "registry only",
                 ("; named " + ", ".join("%s %d" % kv for kv in sorted(s["fx"].items()))) if s["fx"] else "",
                 ", ".join("%s %d" % kv for kv in sorted(s["execn"].items())) or "none"))
        c = criteria(s)
        _log(tac, "ARB5 go-live %s: %s" % ("ready" if c["ready"] else "not ready", "; ".join(
            "%s %s (%s)" % (n, "ok" if ok else ("FAIL" if ok is False else "owner"), d) for n, ok, d in c["rows"])))
        _mod("twai_arb5b").summary(tac)   # ARB5b: its summary line (own switch)
    except Exception as e:  # noqa: BLE001
        _err(tac, "summary", e)
