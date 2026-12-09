"""twai_late.py - LATE1: late own or allied units get their role at once, Claude is asked on own reinforcements (02.12.2026).

Why: architecture review 02.12. (twai_dev/docs/ARCHITECTURE_REVIEW_20261202.md, step 1). Tactician.set_plan gives a
role-less unit the default role and applies the general rule, but only when a plan is set. Between plans a unit that
appears later (own reinforcements, a second own or allied army A2.x; the Lua bridge numbers every army of the AI
alliance, twai_exec.parse_state gives them all side "A") has no role and halts in "others" until the next full plan
(game test 20261202_003728: A1.22 "task: - holds" for minutes). And Claude heard of enemy reinforcements, not of own.

1. roles (Tactician.step hook right before line1 is read, field step only): every living own unit without a role gets
   the role set_plan would give it (the default plan role, else line1; a general unit gets "general", the hard rule of
   set_plan). The default plan is computed only when such a unit exists (it runs the TR1 and TERR planners, as in
   set_plan and GATHER1). Log once per unit: "LATE1: A1.22 arrived without a role, gets reserve".
2. observe (Tactician.observe hook beside the enemy reinforcements check): own ids seen in the deployment and on the
   first battle tick are the start army. When LATE1_ASK_MIN or more new own units are pending, or the first unit of a
   new army prefix (A2) arrives, Claude gets the reason "Own reinforcements: ..." (an OBJ_REASONS and QUICK_REASONS
   prefix) with the ids, their spawn area and the distance to the main army. A lone arrival pending for LATE1_PEND_S
   is dropped (logged once, no ask).
3. brief_lines (Tactician.briefing): one line with the GATHER1 meeting point while a gather runs.
State tac._late1. Never raises. Switch LATE1_ON (False: no state, no log, roles and asks as before).
4. LATE1s (rebuild package 21, owner answer A9 and open item 1 of 04.12.2026): late units in a siege. Late is LATE1's
   own rule: a living own unit (no ship) that was not in the start army (state base of item 2). What existed: the siege
   chain gives every unit a job by its type (twai_siege.SiegeAttack.step by role, Tactician.siege_assign a siege role,
   the general the general branch), so LATE1s only adds the owner's placement:
   - siege_attack (Tactician.step, siege attack branch, before its return): a late foot unit outside the city joins
     the nearest assault group. A docked tower or ladder with room (the follow quota of update_follow, of GQ1 with a
     gate open) nearer than the gate queue point (GQ1 hold point of the open gate, else the staging point): it joins
     the follow mechanism (SiegeAttack.follow, "Follow" group). Else it stays in today's flow, which is the gate queue
     (GQ1 with a gate open, else the staging line). Riders, missiles and artillery keep the siege attack's job.
   - siege_defence (Tactician.siege_finish after siege_step): a late unit with the siege role "reserve" whose order is
     the idle reserve move waits at the main square (victory point) instead of behind the fight. Reactions, blocks,
     chokes, the wall and the square role (siege_assign, siege_step) keep it as for any reserve.
   - A late general keeps the general rule (role "general" as set_plan gives it, the siege general branch).
   Log "LATE1s:" once per unit and decision. State tac._late1s. Switch LATE1S_ON (False: today's siege orders).
"""
import math
import sys

LATE1_ON = True            # owner 17.11.: new switches on
LATE1_ASK_MIN = 2          # owner brief 02.12.: this many new own units after the battle start ask Claude
LATE1_PEND_S = 60          # chosen: a lone arrival waits this long for a partner, then it is dropped without an ask
LATE1S_ON = True           # LATE1s (owner A9 and open item 1, 04.12.2026): late units in a siege get the owner's job
LATE1S_SQ_GAP_M = 30.0     # chosen: late reserves at the main square stand this far apart (one unit front)


def state(tac):
    s = tac.__dict__.get("_late1")
    if s is None:
        s = tac._late1 = {"base": set(), "armies": set(), "init": False, "seen": set(), "pend": {}, "said": set()}
    return s


def _cent(us):
    us = list(us)
    if not us:
        return None
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def _army(uid):
    return uid.rpartition(".")[0]


def _ids(ids):
    import twai_gather as GTR
    return GTR._ids(ids)   # "A1.13-A1.16" for a run, else a comma list (GATHER1's formatter)


# ---------------------------------------------------------------- 1. roles
def roles(tac, st):
    """Tactician.step hook: role-less living own units get the set_plan role (default plan role, general rule)."""
    if not LATE1_ON:
        return
    try:
        _roles(tac, st)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("LATE1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _roles(tac, st):
    if getattr(tac, "plan", None) is None or not isinstance(getattr(tac, "roles", None), dict):
        return
    miss = [u for u in tac.own(st) if u["id"] not in tac.roles]
    if not miss:
        return
    s = state(tac)
    dflt = {r["unit"]: r["role"] for r in tac.default_plan(st).get("roles") or []}   # the set_plan rule
    for u in miss:
        uid = u["id"]
        role = "general" if tac.is_general(u) else dflt.get(uid, "line1")   # set_plan: the general is the general
        tac.roles[uid] = role
        if uid not in s["said"]:
            s["said"].add(uid)
            why = "back without a role" if uid in s["base"] else "arrived without a role"
            tac.log("LATE1: %s %s, gets %s" % (uid, why, role))


# ---------------------------------------------------------------- 2. Claude occasion
def observe(tac, st):
    """Tactician.observe hook: own reinforcements after the battle start -> the Claude reason "Own reinforcements"."""
    if not LATE1_ON:
        return
    try:
        _observe(tac, st)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("LATE1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _observe(tac, st):
    s = state(tac)
    now = st.get("tick") or 0
    own_all = [u for u in st.get("units") or [] if u.get("side") == "A" and u.get("kind") != "ship"]
    deploy = st.get("phase") == "deploy" or getattr(tac, "phase", None) in (None, "deploy")
    if deploy or not s["init"]:   # the start army: every own id of the deployment and of the first battle tick
        s["init"] = not deploy
        s["base"] |= {u["id"] for u in own_all}
        s["armies"] |= {_army(u["id"]) for u in own_all}
        return
    for u in own_all:
        uid = u["id"]
        if uid in s["base"] or uid in s["seen"] or u.get("men", 0) <= 0:
            continue
        s["seen"].add(uid)
        s["pend"][uid] = now
    if not s["pend"]:
        return
    new_army = sorted({_army(u) for u in s["pend"]} - s["armies"])
    if len(s["pend"]) >= LATE1_ASK_MIN or new_army:
        _ask(tac, st, s, new_army)
        return
    for uid, t0 in list(s["pend"].items()):
        if now - t0 >= LATE1_PEND_S:
            s["pend"].pop(uid)
            tac.log("LATE1: %s arrived alone, no Claude ask" % uid)


def _ask(tac, st, s, new_army):
    ids = sorted(s["pend"])
    s["pend"] = {}
    s["armies"] |= {_army(u) for u in ids}
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
    us = [by[u] for u in ids if u in by]
    c = _cent(us)
    main = [u for u in tac.own(st) if u["id"] in s["base"]]
    mc = _cent(main)
    where = "near (%.0f, %.0f)" % c if c else "at an unknown spot"
    if c and mc:
        where += ", %.0f m from the main army" % math.hypot(c[0] - mc[0], c[1] - mc[1])
    text = "Own reinforcements: %s (%d unit%s%s) arrived %s" % (
        _ids(ids), len(ids), "" if len(ids) == 1 else "s", (", new army %s" % ", ".join(new_army)) if new_army else "",
        where)
    g = _gather_pt(tac)
    if g:
        text += "; GATHER1 meeting point (%.0f, %.0f)" % g
    tac.ask(text)
    tac.log("LATE1: Claude asked: %s" % text)


# ---------------------------------------------------------------- 3. briefing line
def _gather_pt(tac):
    import twai_gather as GTR
    if not GTR.active(tac):
        return None
    ep = (tac.__dict__.get("_gather1") or {}).get("ep") or {}
    return ep.get("pt")


def brief_lines(tac, st=None):
    """Tactician.briefing hook: one line while GATHER1 gathers the two parts (else nothing)."""
    if not LATE1_ON:
        return []
    try:
        pt = _gather_pt(tac)
        if not pt:
            return []
        ep = tac._gather1["ep"]
        return ["GATHER1: own reinforcements %s meet the main army at (%.0f, %.0f); the line forms there, then the "
                "engine goes on (hold or advance)." % (_ids(ep.get("ids") or []), pt[0], pt[1])]
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------- 4. LATE1s: late units in a siege
def _T(tac):   # the tactician's module (tests load it under other names, not always in sys.modules)
    import importlib
    return sys.modules.get(type(tac).__module__) or importlib.import_module("twai_tactics")


def _s_mem(tac):
    m = tac.__dict__.get("_late1s")
    if m is None:
        m = tac._late1s = {"said": set(), "err": False}
    return m


def _s_err(tac, e):
    m = _s_mem(tac)
    if not m["err"]:
        m["err"] = True
        try:
            tac.log("LATE1s error: %s: %s (today's siege orders)" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _s_say(tac, key, text):
    m = _s_mem(tac)
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def late_units(tac, st):
    """LATE1's rule: own living units (no ships, tac.own) not in the start army (deployment and first battle tick).
    Empty while LATE1 has no start army (LATE1_ON off or before the first battle tick)."""
    s = tac.__dict__.get("_late1")
    if not s or not s.get("init"):
        return []
    return [u for u in tac.own(st) if u["id"] not in s["base"]]


def _kind(tac, u):
    """The class SiegeAttack.step puts a unit in: general, rider, artillery, missile or foot."""
    if tac.is_general(u):
        return "general"
    T = _T(tac)
    r = tac.eff_role(u)
    if T.is_cav(r) or r in ("elephant", "chariot"):
        return "rider"
    if r == "artillery":
        return "artillery"
    return "missile" if T.is_missile(r) else "foot"


def _general(tac, u):
    """The general rule of set_plan: a late general is the general (role "general"); the siege keeps its general branch."""
    if isinstance(getattr(tac, "roles", None), dict) and tac.roles.get(u["id"]) is None:
        tac.roles[u["id"]] = "general"
    _s_say(tac, (u["id"], "general"), "LATE1s: %s arrived late, a general: the general rule (siege general branch, "
                                      "no assault group and no square)" % u["id"])


def siege_attack(tac, st, used):
    """Tactician.step hook (siege attack branch, before siege_attack_finish): a late foot unit joins the nearest
    assault group. Never raises."""
    if not LATE1S_ON:
        return
    try:
        _attack(tac, st, used)
    except Exception as e:  # noqa: BLE001
        _s_err(tac, e)


def _attack(tac, st, used):
    late = late_units(tac, st)
    if not late:
        return
    sa = getattr(tac, "siege_attack", None)
    for u in sorted(late, key=lambda x: x["id"]):
        k = _kind(tac, u)
        if k == "general":
            _general(tac, u)
        elif k != "foot":
            _s_say(tac, (u["id"], "keep"), "LATE1s: %s arrived late (%s): keeps the siege attack's %s job" % (
                u["id"], k, k))
        elif sa is not None and sa.sector is not None:
            _join(tac, st, sa, u, used)


def _join(tac, st, sa, u, used):
    """Owner open item 1: the nearest assault group, wall group (a docked tower or ladder with room) or gate queue."""
    import twai_gatequeue as GQ
    SG = sys.modules.get("twai_siege") or __import__("twai_siege")
    uid, c, now = u["id"], tac.city, st["tick"]
    if uid in used or u.get("routing") or uid in sa.follow or uid in sa.jobs or uid in sa.no_follow \
            or uid in (getattr(tac, "hands_off", None) or ()) or (sa.burn and uid in sa.burn.get("units", ())):
        return
    if c.is_inside(u["x"], u["z"]) is True or tac.elevated(u) is True:
        return                                   # inside or on the wall: the assault in the city leads it already
    stage = tuple(sa.sector["stage"])
    opened = [g for g in c.gates if sa.gate_open(st, g)]   # this tick (sa.open_gates is the last tick's)
    if opened:
        g = min(opened, key=lambda x: _d(x["pos"], stage))
        gp, gname = GQ.hold_point(g, stage, c.is_inside), g["name"]
    else:
        gp, gname = stage, "the staging line before %s" % sa.sector["gate"]["name"]
    d_gate = _d(_p(u), gp)
    best = None
    if sa.phase in ("assault", "breach", "city"):
        cap = GQ.GQ_TOWER_UNITS if (opened and SG.ATT_GATE_QUEUE) else SG.ATT_FOLLOW_UNITS
        for k, dk in sorted(sa.docked.items()):
            have = sum(1 for f in sa.follow.values() if f.get("k") == k)
            d = _d(_p(u), dk["to"])
            if have < cap and (best is None or d < best[0]):
                best = (d, k, dk)
    if best is not None and best[0] < d_gate:
        d, k, dk = best
        sa.follow[uid] = {"k": k, "to": tuple(dk["to"]), "since": now, "late1s": True}
        dk["sent"] = dk.get("sent", 0) + 1
        tac.notes[uid] = "LATE1s: arrived late, joins the wall group over wall piece %d" % k
        _s_say(tac, (uid, "wall", k), "LATE1s: %s arrived late, joins the wall group over the docked piece at wall "
               "piece %d (%.0f m; gate queue %.0f m at %s)" % (uid, k, d, d_gate, gname))
        return
    _s_say(tac, (uid, "gate", gname), "LATE1s: %s arrived late, joins the gate queue at %s (%.0f m; %s)" % (
        uid, gname, d_gate, ("wall group %.0f m" % best[0]) if best else "no docked piece with room"))


def siege_defence(tac, st, groups):
    """Tactician.siege_finish hook (after siege_step): the idle reserve move of a late unit goes to the main square.
    Returns the groups (a changed copy, or the same list). Never raises."""
    if not LATE1S_ON:
        return groups
    try:
        return _defence(tac, st, groups)
    except Exception as e:  # noqa: BLE001
        _s_err(tac, e)
        return groups


def _defence(tac, st, groups):
    late = late_units(tac, st)
    if not late:
        return groups
    c, sr = tac.city, getattr(tac, "siege_roles", None) or {}
    res = []
    for u in sorted(late, key=lambda x: x["id"]):
        r = (sr.get(u["id"]) or ("",))[0]
        if tac.is_general(u):
            _general(tac, u)
        elif r == "reserve":
            res.append(u)
        elif r:
            _s_say(tac, (u["id"], "role", r), "LATE1s: %s arrived late, keeps its siege role %s" % (u["id"], r))
    if not res:
        return groups
    idle = {}
    for i, g in enumerate(groups):
        us = g.get("units") or []
        if len(us) == 1 and g.get("task") == "move" and g.get("name") == "reserve %s" % us[0]:
            idle[us[0]] = i
    out = list(groups)
    n = 0
    sq = [u for u in res if u["id"] in idle]
    for u in sq:
        uid = u["id"]
        g = groups[idle[uid]]
        spot = _square_spot(c, n, len(sq), g.get("face"))
        n += 1
        out[idle[uid]] = dict(g, to=[spot[0], spot[1]], positions=[{"unit": uid, "x": spot[0], "z": spot[1]}],
                              run=_d(_p(u), spot) > 120)
        tac.notes[uid] = "LATE1s: reserve at the main square (arrived late)"
        _s_say(tac, (uid, "square"), "LATE1s: %s arrived late, reserve at the main square (%.0f, %.0f) instead of "
               "(%.0f, %.0f)" % (uid, spot[0], spot[1], g["to"][0], g["to"][1]))
    return out


def _square_spot(c, i, n, face):
    """Spot i of n late reserves on a line through the main square, across the facing (LATE1S_SQ_GAP_M apart)."""
    SG = sys.modules.get("twai_siege") or __import__("twai_siege")
    px, pz = float(c.plaza[0]), float(c.plaza[1])
    fx, fz = ((face[0] - px), (face[1] - pz)) if face else (0.0, 1.0)
    L = math.hypot(fx, fz) or 1.0
    lat = (fz / L, -fx / L)
    off = (i - (n - 1) / 2.0) * LATE1S_SQ_GAP_M
    p = (px + lat[0] * off, pz + lat[1] * off)
    return p if SG.walkable(c, p) else (px, pz)
