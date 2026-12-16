"""twai_genescape.py: GE1 (owner 18.11., game test 20261118_080532, Befund cav points 3 and 7, inf point 10), switch
GE1_ON. Field battles only: in a siege (twai_pikepin.field False) every hook returns the old value.
1. Worn general (H1 level >= GN1_END_LEVEL or men share < GN1_END_MEN): GN1 starts no duel, 2 against 1, hunt or F5
   turn (worn(), hooks in twai_genplus._start and counter_ok). A running GN1 job ends as before (_keep).
2. Escape (escape(), hook in Tactician.general_escape): an enemy rider in contact that is as fast as he or faster
   (speed_run from the unit data on both sides): he rides without pause to a point GE1_BEHIND_M behind the nearest own
   foot unit within GENERAL_ALONE_M (spears preferred), on the far side from the chaser, re-aimed every tick. No such
   unit: he turns and fights the chaser (kept while it touches him). Slower enemies: the old Z13z10 legs, here 3 s and
   12 m (siege and Z13z7 keep GENERAL_ESC_S 10 and 6 m). help_groups(): the chosen foot unit attacks the chaser once it
   is within GE1_HELP_M (hook after general_guard_groups).
3. DG1 (dg1_keep(), hook in twai_disengage._run): a withdraw of the general does not end "at its target" while he lost
   men in the last 4 s and an enemy is in contact.
4. general_group(): while GN1 runs a 2 against 1 or duel job on the general, GN1 comes before SU1; SU1 takes him only in
   an emergency (the unit it would cover is at H1 level >= PT1_BREAK_LEVEL). joiner(): the forecast also counts the own
   general (mounted, men >= GN1_MEN, level < 4, no GE1 job) and missile cavalry with ammunition 0 or skirmishing (SK1)
   within its range of the target. pins(): st["pk1_pinned"] published before GN1's pike check (directives run before
   SP2 publishes it).
5. ARB1c (GE1_ARB_ON): every tick the job gives a unit a group (the general, the foot unit he rides to, the helpers),
   arb() writes its emergency claim (twai_arbclaim); at "escape over" (_end) the claims are released.
Never raises. Imports TWAI modules lazily (twai_genplus imports this module)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import importlib
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed
import sys

GE1_ON = True            # GE1 (owner 18.11.): the general's escape and the GN1 / SU1 / DG1 / forecast repairs round him
GE1_ESC_S = 3            # field: a new Z13z10 escape leg after this many seconds (owner, Befund point 3: was 10)
GE1_ARRIVE_M = 12.0      # field: ... or when he is this close to the leg end (executor SLOT_REACHED; was 6 m)
GE1_BEHIND_M = 25.0      # the escape point lies this far behind the foot unit's centre (CONTACT: out of its melee)
GE1_SPEAR_M = 60.0       # a spear or pike unit wins unless another foot unit is this much nearer (missile foot: 2x)
GE1_THROUGH_DEG = 45.0   # a foot unit is skipped when the chaser stands nearer to it within this angle of his path
GE1_FOLLOW_M = 60.0      # the ride goes on while the chaser stays within this of him ...
GE1_LOST_S = 3           # ... and ends when it stayed farther this many seconds
GE1_JOB_S = 60           # an escape ends after this many seconds at the latest
GE1_HELP_M = 60.0        # the chosen foot unit attacks the chaser once the chaser is this close to it
GE1_SK1_M = 150.0        # forecast: a skirmishing missile rider counts within its range of the target (unknown: this)
GE1_RESEND_M = 3.0       # fix 18.11.: an escape leg goes out when it moved more than this (executor filter 25 m)
GE1_REFUGE_ON = True     # GE1 fix 15.12.: another general is no refuge (game test 20261215_083702: A2.1 rode to the lone general A1.13)
GE1_ARB_ON = True        # ARB1c: GE1 writes emergency claims (twai_arbclaim) for the units its job holds
INF = 1e9


def _T(tac):   # the tactician's module (tests load it under other names, not always in sys.modules)
    return sys.modules.get(type(tac).__module__) or importlib.import_module("twai_tactics")


from twai_unitq import dist_xz as _d


from twai_unitq import alive_visible as _alive


def _mods():
    import twai_noretreat as NR, twai_genstrike as GS, twai_pikepin as PP  # noqa: E401
    return NR, GS, PP


def field(tac):
    """True in a field battle (not a siege attack or defence); twai_pikepin's rule."""
    try:
        return _mods()[2].field(tac)
    except Exception:  # noqa
        return False


def on(tac):
    return GE1_ON and field(tac)


def _mem(tac, now):
    m = tac.__dict__.get("ge1")
    if m is None or (m["tick"] is not None and now < m["tick"]):   # a new battle: fresh memory
        m = tac.ge1 = {"job": None, "tick": None, "said": {}, "broken": False}
    m["tick"] = now
    return m


def _err(tac, ex):
    m = tac.__dict__.get("ge1") or {}
    if not m.get("broken"):
        m["broken"] = True
        try:
            tac.log("GE1: error (%s: %s), old rules this tick" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


def _B5B():
    return sys.modules.get("twai_arb5b") or __import__("twai_arb5b")


def arb(tac, j, uids, why, now, free=False, src=None):
    """ARB1c (switches GE1_ARB_ON, twai_genfight.GE2_ARB_ON): writes the claim of each unit in uids (twai_arbclaim.write,
    src GE1 or GE2 by the job, class emergency through twai_arbiter.OWNERS) and remembers the unit in j["arb"].
    A live exit claim is never overwritten. free=True: the remembered units that still hold a claim of that writer are
    released (job over). ARB1 off or a
    siege: no claim (twai_arbclaim's gate). GE1 and GE2 never ask may_take (an emergency always takes). Never raises:
    on an error no claim, the orders stay as before."""
    try:
        import twai_arbclaim as ARB
        src = src or ("GE2" if j.get("ge2") else "GE1")
        if free:
            for u in j.pop("arb", ()):
                if (ARB.claim_of(tac, u) or {}).get("src") == src:
                    ARB.release(tac, u)
            return
        if not (__import__("twai_genfight").GE2_ARB_ON if src == "GE2" else GE1_ARB_ON):
            return
        for u in uids:
            if u and (ARB.claim_of(tac, u, now) or {}).get("cls") == "exit":
                continue                      # a live exit claim stays (WF1 enforcement, Plan_ARB.md section 6)
            if u and ARB.write(tac, u, src, why, now) is not None:
                j.setdefault("arb", set()).add(u)
    except Exception as ex:  # noqa
        try:
            if not tac.__dict__.get("_ge1arb"):   # logged once per battle tactician
                tac.__dict__["_ge1arb"] = True
                tac.log("GE1: claim error (%s: %s), no ARB1c claims" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


from twai_unitq import h1_level0 as _level


def job(tac, now=None):
    """The running GE1 escape job (seen within 2 s), or None."""
    m = tac.__dict__.get("ge1")
    j = m and m["job"]
    if not j or (now is not None and now - j["seen"] > SPD.window(tac, 2)):   # SPD1
        return None
    return j


# ---------------------------------------------------------------- 1. worn general
def worn(tac, g):
    """GN1 gate (owner 18.11.): the general is worn (H1 level 4+ or men share under GN1_END_MEN). False: switch off."""
    if not on(tac):
        return False
    try:
        if not tac.is_general(g):
            return False
        GNP = sys.modules.get("twai_genplus") or __import__("twai_genplus")
        return _level(tac, g["id"]) >= GNP.GN1_END_LEVEL or _mods()[1].men_share(tac, g) < GNP.GN1_END_MEN
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


# ---------------------------------------------------------------- 2. escape
def _cav(tac, u):
    return u.get("kind") == "cav" or _T(tac).is_cav(tac.db.role_of(u))


def catches(tac, g, e):
    """Enemy rider e is as fast as the general or faster (speed_run of both from the unit data)."""
    NR = _mods()[0]
    if not _cav(tac, e):
        return False
    se, sg = NR.speed(tac, e), NR.speed(tac, g)
    return bool(se) and (not sg or se >= sg)


def _mate(tac, st, a, off):
    """GE1 fix 15.12.: another own foot unit (no general, alive, not withdrawn) within GENERAL_ALONE_M of a: a is part of a
    group. A lone unit stays a candidate but costs GE1_SPEAR_M more (a grouped unit wins when both exist)."""
    lim = _T(tac).GENERAL_ALONE_M
    return any(b["id"] != a["id"] and _alive(b) and b["id"] not in off and not tac.is_general(b) and not _cav(tac, b)
               and b.get("kind") != "ship" and tac.db.role_of(b) not in ("artillery", "elephant", "chariot")
               and _d(a, b) <= lim for b in tac.own(st))


def _foot(tac, st, g, c):
    """(unit, cost) candidates: own foot within GENERAL_ALONE_M, not routing, not behind the chaser. GE1 fix 15.12.
    (GE1_REFUGE_ON): never another general (a lone general is no group to fight beside)."""
    T = _T(tac)
    off = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "retreating", {}) or {})
    out = []
    for a in tac.own(st):
        if a["id"] == g["id"] or not _alive(a) or a["id"] in off or a.get("kind") == "ship" or _cav(tac, a):
            continue
        r = tac.db.role_of(a)
        if r in ("artillery", "elephant", "chariot"):   # foot only (owner: spear or foot unit)
            continue
        if GE1_REFUGE_ON and tac.is_general(a):
            continue
        d = _d(g, a)
        if d > T.GENERAL_ALONE_M:
            continue
        dc = _d(c, a)
        if dc < d:
            ang = abs(math.degrees(math.atan2(a["x"] - g["x"], a["z"] - g["z"])
                                   - math.atan2(c["x"] - g["x"], c["z"] - g["z"]))) % 360.0
            if min(ang, 360.0 - ang) < GE1_THROUGH_DEG:
                continue                      # the chaser stands in his way to it
        spear = T.is_spear(tac.db.get(a["type"]) or {}, r)
        lone = GE1_REFUGE_ON and not _mate(tac, st, a, off)   # GE1 fix 15.12.: a lone unit is a weaker refuge
        out.append((a, d + (0.0 if spear else 2 * GE1_SPEAR_M if T.is_missile(r) else GE1_SPEAR_M)
                    + (GE1_SPEAR_M if lone else 0.0)))
    return out


def _point(tac, a, c, g):
    vx, vz = a["x"] - c["x"], a["z"] - c["z"]
    n = math.hypot(vx, vz)
    if n < 1.0:
        vx, vz = a["x"] - g["x"], a["z"] - g["z"]
        n = math.hypot(vx, vz) or 1.0
    p = (a["x"] + vx / n * GE1_BEHIND_M, a["z"] + vz / n * GE1_BEHIND_M)
    return tac.clamp_to_map(p) if hasattr(tac, "clamp_to_map") else p


def _end(tac, m, j, why, now):
    m["job"] = None
    arb(tac, j, (), why, now, free=True)      # ARB1c: the units of the job are free at once
    tac.gen_esc_last = (j["chaser"], now)     # Z13z11: his spot keeps 80 m from the chaser for 30 s
    tac.log("GE1: general %s escape from %s over (%s)" % (j["gen"], j["chaser"], why))


def _keep(tac, st, g, j, now, closing=None):
    """End reason of a running GE1 job (GE2 passes its closing(tac, g, c): a chaser that closes in is not "far"), or None."""
    NR = _mods()[0]
    c = st["by_id"].get(j["chaser"])
    if not _alive(c):
        return "%s routs or is gone" % j["chaser"]
    if now - j["t0"] > GE1_JOB_S:
        return "%d s" % GE1_JOB_S
    d = _d(g, c)
    if d > _T(tac).CONTACT:
        hold = next((a for a in tac.own(st) if a["id"] != g["id"] and not TRIP.rt(a, "T01-211", "twai_genescape._keep") and NR.touching(a, [c])), None)
        if hold is not None:
            return "%s caught by %s" % (c["id"], hold["id"])
    far = d > GE1_FOLLOW_M and not (closing and closing(tac, g, c))
    j["far"] = (j["far"] if j["far"] is not None else now) if far else None
    if j["far"] is not None and now - j["far"] >= GE1_LOST_S:
        return "clear of %s" % c["id"]
    return None


def _escape(tac, st, g, foes, on_him, committed):
    import twai_genfight as GX   # GE2 (owner 18.11.): fight and call help rather than run from a faster rider
    if GX.on(tac, g):
        return GX.escape(tac, st, g, foes, on_him, committed)
    NR = _mods()[0]
    now = st["tick"]
    m = _mem(tac, now)
    j = m["job"]
    if j is not None and (now - j["seen"] > SPD.window(tac, 2) or j["gen"] != g["id"]):   # SPD1
        m["job"] = j = None                   # another rule had him: a new start is needed
    if j is not None:
        why = _keep(tac, st, g, j, now)
        if why:
            _end(tac, m, j, why, now)
            j = None
    if j is None:
        cs = [e for e in on_him if _alive(e) and catches(tac, g, e)]
        if not cs:
            return None
        c = min(cs, key=lambda e: _d(e, g))
        j = m["job"] = {"gen": g["id"], "chaser": c["id"], "t0": now, "far": None, "foot": None, "fight": False,
                        "seen": now}
        tac.gen_esc = None
        if committed:
            tac.gen_strike, tac.gen_hold, tac.gen_cool = None, None, now + 8   # another enemy on him: strike over
    j["seen"] = now
    c = st["by_id"][j["chaser"]]
    tac.gen_esc_last = (c["id"], now)
    if j["fight"] and NR.touching(g, [c]):
        a = None                              # he turned to fight: kept while the chaser touches him
    else:
        cands = _foot(tac, st, g, c)
        a = next((x for x, _ in cands if x["id"] == j["foot"]), None) or (
            min(cands, key=lambda t: t[1])[0] if cands else None)
    if a is None:
        if not j["fight"]:
            tac.log("GE1: general %s cannot outrun %s and no own foot within %.0f m: he fights back" % (
                g["id"], c["id"], _T(tac).GENERAL_ALONE_M))
        j["fight"], j["foot"] = True, None
        tac.notes[g["id"]] = "GE1: fights back against %s (no own foot in reach)" % c["id"]
        return {"name": "General escapes GE1: fights back", "units": [g["id"]], "task": "attack", "target": c["id"],
                "run": True, "on_target_lost": "halt", "cycle": False, "ge1": True}
    if a["id"] != j["foot"]:
        tac.log("GE1: general %s rides from %s (as fast as he) to own foot %s, %.0f m (owner 18.11.)" % (
            g["id"], c["id"], a["id"], _d(g, a)))
    j["fight"], j["foot"] = False, a["id"]
    p = __import__("twai_exitpoint").path_st(tac, st, g, _point(tac, a, c, g), "GE1", [a["id"], c["id"]])   # ARB7c
    tac.notes[g["id"]] = "GE1: rides behind %s away from %s" % (a["id"], c["id"])
    return {"name": "General escapes GE1", "units": [g["id"]], "task": "move", "to": list(p), "shape": "free",
            "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True, "ge1": True}


def resend(grp, prev, o):
    """twai_exec.Executor.changed hook (fix 18.11.): True when a move of a GE1-flagged escape group (field only, the
    flag is set by escape() and the field Z13z10 legs) moved more than GE1_RESEND_M since the last order sent."""
    try:
        return bool(GE1_ON and grp and grp.get("ge1") and prev and prev[0] == "move" and o[0] == "move"
                    and math.hypot(prev[1] - o[1], prev[2] - o[2]) > GE1_RESEND_M)
    except Exception:  # noqa
        return False


def escape(tac, st, g, foes, on_him, committed=False):
    """Hook in Tactician.general_escape: (group or None, leg seconds, leg arrival metres). A group = GE1 escape or
    fight back; None = the old Z13z10 legs with the returned timing (siege or switch off: GENERAL_ESC_S and 6 m)."""
    old = (None, _T(tac).GENERAL_ESC_S, 6.0)
    if not on(tac):
        return old
    try:
        grp = _escape(tac, st, g, foes, on_him, committed)
        j = job(tac, st["tick"]) if grp else None
        if j is not None:   # ARB1c: the general and the foot unit he rides to belong to the job (emergency claims)
            arb(tac, j, (g["id"], j.get("foot")), "%s from %s" % (grp["name"], j["chaser"]), st["tick"])
            _B5B().note(tac, g["id"], "GE2" if j.get("ge2") else "GE1", grp, st["tick"])   # ARB5b: the job group
        return grp, GE1_ESC_S, GE1_ARRIVE_M
    except Exception as ex:  # a running battle must not stop because of one rule
        (tac.__dict__.get("ge1") or {})["job"] = None
        _err(tac, ex)
        return old


def help_groups(tac, st, foes, used):
    """Hook after Tactician.general_guard_groups: the GE1 / GE2 helpers (_help_groups), then CMD3 fix 15.12.: the help
    of a general under attack (twai_gencover: foot groups here, riders offered to the ARB5 rider owner)."""
    out = _help_groups(tac, st, foes, used)
    if on(tac):
        out = list(out) + __import__("twai_gencover").groups(tac, st, foes, used)
    return out


def _help_groups(tac, st, foes, used):
    """The foot unit the general rides to attacks the chaser once it is within GE1_HELP_M (not when that unit is used
    already or fights another enemy)."""
    if not on(tac):
        return []
    try:
        NR = _mods()[0]
        j = job(tac, st["tick"])
        if j is not None and j.get("ge2") and j["fight"]:   # GE2: the helpers called to the general's fight
            out = __import__("twai_genfight").help_groups(tac, st, foes, used, j)
            arb(tac, j, [u for x in out for u in x["units"]], "helps the general against %s" % j["chaser"], st["tick"])
            _B5B().notes(tac, out, "GE2", st["tick"])         # ARB5b: the helpers' job groups
            return out                                       # ARB1c: the helpers' emergency claims
        if j is None or j["foot"] is None or j["foot"] in used:
            return []
        a, c = st["by_id"].get(j["foot"]), st["by_id"].get(j["chaser"])
        if not _alive(a) or not _alive(c) or _d(a, c) > GE1_HELP_M \
                or any(e["id"] != c["id"] for e in NR.touching(a, foes)):
            return []
        m = tac.ge1
        if m["said"].get(a["id"]) != c["id"]:
            m["said"][a["id"]] = c["id"]
            tac.log("GE1: %s attacks %s, the rider chasing the general (%.0f m)" % (a["id"], c["id"], _d(a, c)))
        used.add(a["id"])
        tac.notes[a["id"]] = "GE1: attacks %s, which chases the general" % c["id"]
        arb(tac, j, (a["id"],), "attacks %s, the rider chasing the general" % c["id"], st["tick"])   # ARB1c
        out = [{"name": "Guard general GE1 %s" % a["id"], "units": [a["id"]], "task": "attack", "target": c["id"],
                "run": True, "on_target_lost": "halt"}]
        _B5B().notes(tac, out, "GE1", st["tick"])   # ARB5b: the helper's job group
        return out
    except Exception as ex:  # noqa
        _err(tac, ex)
        return []


def shield(tac, now):
    """Fix 19.11. (game test 20261119_113034, 11:43:07-11:43:14: the general rode to A1.4 while PK1 and H2b sent it to the
    pikes): the foot unit the general rides to while a GE1 or GE2 ride runs, as a set; empty in a siege or on an error.
    H2 and H2b take no job from it (twai_front2b.busy)."""
    try:
        j = job(tac, now) if on(tac) else None
        return {j["foot"]} if j is not None and j.get("foot") and not j.get("fight") else set()
    except Exception:  # noqa
        return set()


# ---------------------------------------------------------------- 3. DG1
def dg1_keep(com, u, men_lost, foes):
    """twai_disengage hook: True = the general's withdraw goes on at its target (he lost men, an enemy in contact)."""
    try:
        tac = getattr(com, "tac", None)
        if men_lost <= 0 or tac is None or not on(tac) or not tac.is_general(u):
            return False
        import twai_disengage as DG
        return bool(DG.contact(u, foes))
    except Exception:  # noqa
        return False


# ---------------------------------------------------------------- 4. GN1 before SU1, forecast joiners, pinned map
def _gn1_busy(tac, st, g):
    m = tac.__dict__.get("gn1") or {}
    j = m.get("job")
    s = tac.__dict__.get("su1")
    return (bool(j) and j.get("kind") in ("cav", "duel") and m.get("last") is not None
            and st["tick"] - m["last"] <= SPD.window(tac, 2) and getattr(s, "gen", None) is None)   # SPD1


def _su1_emergency(tac, st, g, foes):
    NR = _mods()[0]
    s = tac.__dict__.get("su1")
    if s is None:
        return False
    own = tac.own(st)
    got = s._gen_pick(tac, st, g, own, {u["id"]: NR.touching(u, foes) for u in own}, st["tick"])
    PT = sys.modules.get("twai_plantask") or __import__("twai_plantask")
    return bool(got) and _level(tac, got[1]["id"]) >= PT.PT1_BREAK_LEVEL


def general_group(tac, st, g, foes, su_on):
    """Hook in Tactician.general_groups (SU1 / GN1 order): the old order (SU1, then GN1) unless GN1 runs a 2 against 1
    or duel job on him and SU1 has no job and no emergency: then GN1 first. A worn general starts no SU1 strike (SU1
    has no other general job: its cover is a rear strike too)."""
    T = _T(tac)
    SU, GNP = T.SU, T.GNP
    first = False
    lr = __import__("twai_genfight").last_resort(tac, st, g, foes)   # GE2: a worn general's last resort strike
    if lr:
        return lr
    if su_on and getattr(tac.__dict__.get("su1"), "gen", None) is None and worn(tac, g):
        su_on = False   # fix 18.11.: no SU1 strike for a worn general (a running one ends by SU1's own worn rule)
    if on(tac) and su_on and GNP.GN1_ON:
        try:
            first = _gn1_busy(tac, st, g) and not _su1_emergency(tac, st, g, foes)
        except Exception as ex:  # noqa
            _err(tac, ex)
    if first:
        return GNP.general_group(tac, st, g, foes) or SU.general_group(tac, st, g, foes)
    return (SU.general_group(tac, st, g, foes) if su_on else None) or GNP.general_group(tac, st, g, foes)


def joiner(tac, st, m, x):
    """Forecast (_free_own): own unit m counts as a joiner although the old rule drops it: the mounted general (not
    worn, men >= GN1_MEN, no GE1, SU1 or H5 job, no GN1 job on another enemy) or missile cavalry with ammunition 0 or
    skirmishing (SK1) within reach of x."""
    if not on(tac):
        return False
    try:
        if tac.is_general(m):
            GNP = sys.modules.get("twai_genplus") or __import__("twai_genplus")
            GS = _mods()[1]
            gj = (tac.__dict__.get("gn1") or {}).get("job")
            busy = (job(tac, st["tick"]) is not None or getattr(tac.__dict__.get("su1"), "gen", None)
                    or GS.striking(tac) or (gj and x is not None and gj.get("foe") != x["id"]))
            return bool(GS.mounted(tac, m) and GS.men_share(tac, m) >= GNP.GN1_MEN
                        and _level(tac, m["id"]) < GNP.GN1_END_LEVEL and not busy)
        if tac.db.role_of(m) != "missile_cav":
            return False
        if (sys.modules.get("twai_huntchain") or __import__("twai_huntchain")).held(tac, st, m):   # GH5: a rider
            return False                                                       # held by a plan task never comes
        ammo = m.get("ammo")
        if ammo is not None and float(ammo) <= 0:
            return True
        import twai_skirmcav as SKC, twai_pilanow as PN  # noqa: E401
        return bool(x) and SKC.active(tac, m["id"]) and _d(m, x) <= (PN.rng(m, st) or GE1_SK1_M)
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


def pins(tac, st):
    """GN1 pike check: st with this tick's pinned map (published when missing; directives run before SP2 does)."""
    if on(tac) and "pk1_pinned" not in st:
        _mods()[2].publish(tac, st)
    return st
