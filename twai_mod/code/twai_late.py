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
"""
import math

LATE1_ON = True            # owner 17.11.: new switches on
LATE1_ASK_MIN = 2          # owner brief 02.12.: this many new own units after the battle start ask Claude
LATE1_PEND_S = 60          # chosen: a lone arrival waits this long for a partner, then it is dropped without an ask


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
