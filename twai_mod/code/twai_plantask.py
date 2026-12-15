"""twai_plantask.py - PT1 (18.11.): Claude's plan tasks are carried out and protected (engine part).

Owner complaint (session 20261117_235505, report PL1): PK1 took the planned hammer as a pike flanker in all three
battles, H4 and PK1 took the escort, SU1 sent the general against the plan, and prose like "A1.5 kills the skirmishers
E1.4 first, then ..." never reached the engine.

Precedence: emergency > Claude directive > plan task > module job > role default.
Emergencies (the only overrides of a plan task): E1 the unit is about to break (H1 level 4), E2 SU1 serves it (a flanker
hits it soon, wrapped), E3 the general in danger (guard, escape), E4 hopeless, withdraw, retreat, E5 the target routs or
is gone (the task moves to "then" or ends), E6 not catchable or only reachable past a pike front (owner 18.11.: at once
to "then", Claude is asked).

Registry tac.pt1["tasks"][uid] = {kind, target, then, then_from, prio, until, src, t0, status, group, part, started}.
Explicit tasks (answer field "tasks") get "Plan: <uid>" groups (hook in Tactician.step after the guard and elephant
groups, before line 1 and 2 are listed) and join used. Opposite and escort are lock-only entries (group False): the
picker guards (H4, SU1, PK1) read them, the line pairs and escort_groups still place them. The escort is locked only
while free enemy cavalry is within PT1_ESCORT_M of the own general (owner 18.11.).
A rider's task runs from the battle start, a foot task from phase engage on. PT2 (twai_plancheck.py) reports broken
tasks to Claude, writes the briefing lines and the schema. Switch PT1_ON (both modules). Never raises."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_advlock as AL     # ADV2: opposite and refused entries are hints, not locks
import twai_advhint as AH     # ADV45: missile and rider tasks are hints for TWAI's own roles

PT1_ON = True
PT1_KEEP_M = 70.0        # missile units shoot from this distance (as Claude's shoot directive)
PT1_PIKE_M = 40.0        # owner 18.11.: a route this close to an enemy pike front is unreachable
PT1_PIKE_SIDE_M = 15.0   # a dogleg passes a pike block this far beyond PT1_PIKE_M and its half width
PT1_ESCORT_M = 150.0     # owner 18.11.: escort free when his cavalry is bound, routed or farther than this from the general
PT1_ESCORT_GEN = True    # fix 19.11. (field): a rider in contact only with the general is not bound (binders)
PT1_HOLD_OFF_M = 22.0    # hold_off: this far beyond contact, facing the target (18.11.: = PK2_OFF_M, so the holder pins)
PT1_YIELD_SO1_ON = True  # PT1 fix 15.12. (owner): a plan task of a line 1 unit yields to CMD6b's stand-off advance (off = it holds)
PT1_MAX_S = 600          # each part of a task ends after this at the latest
PT1_BREAK_LEVEL = 4      # E1: H1 level of a unit about to break
PT1_SPARE_COST = 1000.0  # owner 18.11.: a tasked unit rescues for SU1 only when no other helper is in time
PT1_SAY_S = 60           # a repeated log line at most this often
ACTIONS = ("attack", "shoot", "hold_off")
FROMS = ("flank", "rear")
FIELD = (None, "field", "ambush")   # fix 18.11. (owner): the 18.11. releases act only here; sieges, settlements unchanged


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _mod5b():
    return sys.modules.get("twai_arb5b") or __import__("twai_arb5b")


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def state(tac):
    s = tac.__dict__.get("pt1")
    if s is None:
        s = tac.pt1 = {"tasks": {}, "plan": 0, "said": {}, "lock": (None, set()), "off": {}, "ask_t": None, "warn": [], "asked": []}
    return s


def say(tac, key, now, text):
    s = state(tac)
    if now - s["said"].get(key, -10 ** 9) >= PT1_SAY_S:
        s["said"][key] = now
        tac.log(text)


def _alive_foes(tac, st):
    return {e["id"]: e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)}


def _text(uid, t, full=False):
    a = "" if t["kind"] == "attack" and not full else t["kind"] + " "
    th = (" then %s%s" % (t["then"], (" " + t["then_from"]) if t["then_from"] else "")) if t["then"] else ""
    return "%s task %s%s%s" % (uid, a, t["target"], th)


def binders(tac, own):
    """Fix 19.11. (PT1_ESCORT_GEN, field only): the own units that bind enemy cavalry for the escort rules. The general
    is none of them: a rider on him (chase or melee) is the danger the escort is for, not a bound rider (session
    20261119_113034 11:43:10: E1.1 on A1.1 released A1.4, PK1 took it). Siege or switch off: all own units, as before."""
    return [a for a in own if not tac.is_general(a)] if PT1_ESCORT_GEN and field(tac) else own


def _escort_bound(tac, st):
    """Owner 18.11.: the escort stays while free enemy cavalry (not in melee, not routing) is near the general.
    Fix 19.11.: in melee only with an own unit other than the general (binders)."""
    own = tac.own(st)
    gens = [g for g in own if tac.is_general(g)]
    if not gens:
        return False
    by = binders(tac, own)
    return any(not TRIP.rt(e, "T01-398", "twai_plantask._escort_bound") and tac.is_free_cav(e, by) and _d(_p(e), _p(gens[0])) <= PT1_ESCORT_M
               for e in tac.foes(st))


def locked(tac, st):
    """Units no module job may take (cached per tick): open explicit tasks, opposite pairs, a bound escort.
    ADV2 (twai_advlock, ADV2_ON): opposite pairs (field) and refused tasks only advise, they lock no unit."""
    if not PT1_ON:
        return set()
    s, now = state(tac), st.get("tick")
    if s["lock"][0] == now and now is not None:
        return s["lock"][1]
    out = set()
    try:
        for uid, t in list(s["tasks"].items()):
            if t["status"] == "done" or (t["kind"] == "escort" and not _escort_bound(tac, st)) or freed(tac, st, uid) \
                    or AL.unlocked(tac, uid, t) or AH.unlocked(tac, st, uid, t):   # ADV2, ADV45: only advise
                continue
            out.add(uid)
    except Exception as ex:  # noqa
        tac.log("PT1: locked failed (%s: %s)" % (type(ex).__name__, ex))
    s["lock"] = (now, out)
    return out


def spare(tac, st):
    """Owner 18.11.: tasked units whose task has not started (target not in contact or range) may rescue for SU1."""
    if not PT1_ON:
        return set()
    return {uid for uid, t in state(tac)["tasks"].items()
            if t["group"] and t["status"] != "done" and t["started"] is None and not AH.unlocked(tac, st, uid, t)}


def su1_skip(tac, st):   # SU1 _pool: locked units stay out, except the spares and holders (they pay PT1_SPARE_COST)
    return {uid for uid in locked(tac, st) - spare(tac, st) if not holds_off(tac, st, uid)}


def spare_cost(tac, st, uid):   # SU1 helper cost: a spare or holder is taken only when no other helper is in time
    return PT1_SPARE_COST if uid in spare(tac, st) or holds_off(tac, st, uid) else 0.0


def field(tac):   # fix 18.11. (owner): every 18.11. release is for field battles only
    return (getattr(tac, "battle", None) or {}).get("kind") in FIELD


def holds_off(tac, st, uid):
    """Fix 18.11. (owner, field): a PT1 hold_off or PK1 HOLD unit out of contact is an SU1 helper (last resort)."""
    u, t = (st.get("by_id") or {}).get(uid), state(tac)["tasks"].get(uid)
    pk = (tac.__dict__.get("_pk1") or {}).get("P") or {}
    return bool(field(tac) and u and not tac.contacts(u, tac.foes(st)) and (
        (t and t["kind"] == "hold_off" and t["part"] == 1 and t["status"] != "done")
        or any(p.get("a") == uid and p.get("st") == "HOLD" for p in pk.values())))


def freed(tac, st, uid):
    """Fix 18.11. (owner, field): True when uid's plan entry binds it no longer (asked by locked, so by SU1, H4, PK1).
    A lock-only entry (opposite, escort, refused) ends for good when its unit or partner routs or is gone."""
    t = state(tac)["tasks"].get(uid)
    if not PT1_ON or t is None or t["status"] == "done":
        return True
    if not field(tac):
        return False
    why = (sys.modules.get("twai_plancheck") or __import__("twai_plancheck")).loose(tac, st, uid, t)
    if why and not t["group"]:
        t["status"], t["why"] = "done", why
        tac.log("PT1: %s %s lock released: %s" % (uid, t["kind"], why))
    return bool(why)


def gen_ok(tac, st, g, foe, foes):
    """SU1 general cover (owner 18.11.): only when the GN1 forecast (twai_forecast) says he can escape."""
    if not PT1_ON:
        return True
    FC = sys.modules.get("twai_forecast") or __import__("twai_forecast")
    span = (sys.modules.get("twai_reply") or __import__("twai_reply")).help_span(tac, st, g, foe, foes)   # REPLY1b
    return FC.escape_ok(tac, st, g, foe, foes, tac.own(st), span=span)


def keeps_target(tac, uid, eid):
    """H2: a unit whose task (or opposite pair) is this enemy keeps it (side changes only)."""
    if not PT1_ON:
        return False
    t = state(tac)["tasks"].get(uid)
    return bool(t) and t["status"] != "done" and current(t) == eid and AL.keeps(tac, t)   # ADV2: not a refused one


def current(t):
    return t["target"] if t["part"] == 1 else t["then"]


def _level(tac, uid):
    return getattr(getattr(tac, "h1", None), "level", lambda _: None)(uid) or 0


def emergency(tac, st, u):
    """E1, E2, E3 (general only), E4 for unit u; text or None."""
    uid = u["id"]
    if _level(tac, uid) >= PT1_BREAK_LEVEL:
        return "E1 about to break"
    su = getattr(tac, "su1", None)
    if su is not None and getattr(su, "tick", None) == st.get("tick") and uid in (getattr(su, "served", None) or ()):
        return "E2 flanked or wrapped"
    if getattr(tac, "hopeless", False) or uid in (getattr(tac, "withdrawn", None) or ()) \
            or uid in (getattr(tac, "retreating", None) or ()) or uid in (getattr(tac, "hands_off", None) or ()):
        return "E4 hopeless or withdraw"
    if tac.is_general(u):
        T = _T()
        t = state(tac)["tasks"].get(uid) or {}
        if any(not TRIP.rt(e, "T01-399", "twai_plantask.emergency") and e["id"] != current(t) and _d(_p(e), _p(u)) < T.GENERAL_ESC_CONTACT_M
               for e in tac.foes(st)):
            return "E3 general in danger"
    return None


def nr_free(tac, st):
    """NR1 gate: a tasked unit may leave a melee for its task unless E1 or E2 (directive units: owner question)."""
    if not PT1_ON:
        return set()
    try:
        by = st.get("by_id") or {}
        ids = {uid for uid, t in state(tac)["tasks"].items() if t["group"] and t["status"] in ("running", "then")}
        return {uid for uid in ids if uid in by and not (emergency(tac, st, by[uid]) or "").startswith(("E1", "E2"))}
    except Exception as ex:  # noqa
        tac.log("PT1: nr_free failed (%s: %s)" % (type(ex).__name__, ex))
        return set()


def _planned(tac, P):
    """The unit whose task has switched to "then" on the pike P: PK1's flanker by plan."""
    return {uid for uid, t in state(tac)["tasks"].items() if t["group"] and t["status"] != "done" and t["part"] == 2
            and t["then"] == P["id"]}


def pk1_lock(tac, st, P):   # PK1 _flanker: a kept flanker that got a plan task is dropped (not P's planned flanker)
    return locked(tac, st) - _planned(tac, P) if PT1_ON else set()


def pk1_out(tac, st, gof, P, kind, ctx):
    """PK1 _recruit: locked units are no recruits; a unit whose task switched to "then" on P is the only recruit.
    Logs when the unit PK1 would have picked is locked."""
    lk = locked(tac, st)
    if not lk:
        return lk
    mine = _planned(tac, P)
    if mine:
        return {u["id"] for u in tac.own(st)} - mine
    PK = sys.modules.get("twai_pikes") or __import__("twai_pikes")
    out = set(ctx["skip"]) | ctx["taken"] | set(tac.directives or {}) | set(ctx["f5"])
    pool = []
    for u in tac.own(st):
        g = gof.get(u["id"]) or {}
        plan = str(g.get("name") or "").startswith("Plan:")
        if u["id"] in out or (not plan and (g.get("task") == "attack" or str(g.get("name") or "").startswith(
                PK.NO_RECRUIT))) or TRIP.rt(u, "T01-400", "twai_plantask.pk1_out") or tac.contacts(u, tac.foes(st)):
            continue
        if kind == "cav" and u.get("kind") == "cav" and not tac.is_general(u) and (
                tac.db.role_of(u) != "missile_cav" or tac.roles.get(u["id"]) in PK.HAM):
            pool.append((tac.roles.get(u["id"]) not in PK.HAM, _d(_p(u), _p(P)), u["id"]))
        elif kind == "foot" and PK._foot(tac, u, ctx["T"]) and tac.roles.get(u["id"]) in ("line2", "reserve") \
                and PK._eta(tac, u, P) <= PK.PK1_FOOT_S:
            pool.append((False, PK._eta(tac, u, P), u["id"]))
    if pool and min(pool)[2] in lk:
        say(tac, ("pk1", min(pool)[2], P["id"]), st.get("tick") or 0,
            "PT1: PK1 wanted %s, kept on its task" % min(pool)[2])
    return lk


def _end(tac, uid, t, why):
    t["status"], t["why"] = "done", why   # fix 19.11.: the briefing shows why (twai_planbrief)
    tac.log("PT1: %s ended: %s" % (_text(uid, t), why))


def _advance(tac, st, uid, t, alive, now):
    """E5, until and the time cap: the current target id, or None when the task ended."""
    cur = current(t)
    e = alive.get(cur)
    if t["part"] == 1 and t["until"] is not None and now > t["until"]:
        if t["then"] in alive and not alive[t["then"]].get("routing"):
            tac.log("PT1: %s task %s: time is up, then %s" % (uid, cur, t["then"]))
            t["part"], t["t1"] = 2, now
            return t["then"]
        _end(tac, uid, t, "its %d s are over, released" % (t["until"] - t["t0"]))
        return None
    if e is None or e.get("routing"):
        if t["part"] == 1 and t["then"] in alive and not alive[t["then"]].get("routing"):
            tac.log("PT1: %s task %s done, then %s" % (uid, cur, t["then"]))
            t["part"], t["t1"] = 2, now
            return t["then"]
        _end(tac, uid, t, "%s routs or is gone, released" % cur)
        return None
    if now - (t["t1"] or now) > PT1_MAX_S:
        _end(tac, uid, t, "%d s cap, released" % PT1_MAX_S)
        return None
    if t["kind"] == "hold_off" and t["part"] == 1 and field(tac):   # fix 18.11. (owner): the hold ends (twai_plancheck)
        return (sys.modules.get("twai_plancheck") or __import__("twai_plancheck")).release(tac, st, uid, t, cur, alive, now)
    return cur


def _unreachable(tac, st, uid, t, u, x, now):
    """Owner 18.11. (E6): not catchable or only past a pike front: at once to "then" (or the end), Claude is asked."""
    T = _T()
    if tac.contacts(u, [x]) or (t["part"] == 1 and t["kind"] == "hold_off"):
        return x
    PK = sys.modules.get("twai_pikes") or __import__("twai_pikes")
    why = None
    PTC = sys.modules.get("twai_plancheck") or __import__("twai_plancheck")
    if not PK.pike(tac.db, x.get("type")) and PTC.fire_blocked(tac, st, u, x, t):   # fix 18.11.: shooter: firing point
        why = "pike front"
    elif not (t["kind"] == "shoot" or T.is_missile(tac.eff_role(u))) and not tac.catchable(u, x, st)[0]:
        why = "cannot catch it"
    if why is None:
        return x
    asked = PTC.ask(tac, st, uid, "%s unreachable: %s" % (x["id"], why))
    nxt = st["by_id"].get(t["then"]) if t["part"] == 1 and t["then"] else None
    tail = "Claude asked" if asked else "Claude is told in the next briefing"
    if nxt is not None and tac.alive(nxt) and not TRIP.rt(nxt, "T01-404", "twai_plantask._unreachable"):
        tac.log("PT1: %s task %s unreachable (%s), then %s, %s" % (uid, x["id"], why, nxt["id"], tail))
        t["part"], t["t1"] = 2, now
        return nxt
    tac.log("PT1: %s task %s unreachable (%s), task ended, %s" % (uid, x["id"], why, tail))
    t["status"] = "done"
    return None


def _group(tac, st, u, x, t, foes):
    T, uid = _T(), u["id"]
    name, role = "Plan: %s" % uid, tac.eff_role(u)
    kind = t["kind"] if t["part"] == 1 else "attack"
    frm = t["then_from"] if t["part"] == 2 else None
    PK = sys.modules.get("twai_pikes") or __import__("twai_pikes")
    if t["part"] == 2 and frm is None and PK.pike(tac.db, x.get("type")):
        frm = "flank"   # PK1 rule: pikes are never attacked frontally alone; the "then" unit is the flanker
    if kind == "hold_off":
        dd = max(1e-6, _d(_p(u), _p(x)))
        k = (T.CONTACT + PT1_HOLD_OFF_M) / dd
        to = [x["x"] + (u["x"] - x["x"]) * k, x["z"] + (u["z"] - x["z"]) * k]
        tac.notes[uid] = "Plan task: holds %d m off %s" % (PT1_HOLD_OFF_M, x["id"])
        return {"name": name, "units": [uid], "task": "move", "to": to, "shape": "free", "face": [x["x"], x["z"]],
                "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "run": dd < T.CONTACT + PT1_HOLD_OFF_M - 5}
    if role == "missile_cav" or (T.is_missile(role) and not T.is_cav(role)):
        g = {"name": name, "units": [uid], "task": "attack", "target": x["id"], "keep_range_m": PT1_KEEP_M,
             "on_target_lost": "halt"}
    elif T.is_cav(role) and (T.is_spear(tac.db.get(x["type"]), tac.db.role_of(x)) or frm):
        now = st["tick"]
        old = tac.assign.get(uid, (None, now))
        tac.assign[uid] = (x["id"], old[1] if old[0] == x["id"] else now)
        fwd, lat = tac.axes()
        g = tac.flank_order(st, u, foes, 1 if tac.lat_of(u, T.pos(x), lat) >= 0 else -1, fwd, lat, forced=x["id"])
        g["name"] = name
        if frm:
            g["attack_from"] = frm
    else:
        g = {"name": name, "units": [uid], "task": "attack", "target": x["id"], "run": True, "on_target_lost": "halt"}
        if frm:
            g["attack_from"] = frm
    tac.notes[uid] = "Plan task: %s %s%s" % ("shoots" if g.get("keep_range_m") else "attacks", x["id"],
                                             (" then %s" % t["then"]) if t["part"] == 1 and t["then"] else "")
    return g


def groups(tac, st, foes, used, have=()):
    """Tactician.step hook (field, after the guard and elephant groups): "Plan: <uid>" groups; their units join used."""
    if not PT1_ON:
        return []
    s = state(tac)
    if not s["tasks"] or st.get("phase") == "deploy" or tac.phase in (None, "deploy"):
        return []
    try:
        return _groups(tac, st, foes, used, s)
    except Exception as ex:  # noqa
        tac.log("PT1: groups failed (%s: %s), the engine leads this tick" % (type(ex).__name__, ex))
        return []


def _yields(tac, uid, t):
    """PT1 fix 15.12. (owner): True while CMD6b advances this line 1 unit (twai_cmdlead.advancing, the same question SP3b,
    BF1 and CO1 ask). Once yielded the answer stays True in melee too, so the task does not pull it out of the fight.
    The task, its clock and its lock stay; only the group is not written. Switch PT1_YIELD_SO1_ON. Never raises."""
    if not PT1_YIELD_SO1_ON:
        return False
    try:
        LDm = sys.modules.get("twai_cmdlead") or __import__("twai_cmdlead")
        now = bool(LDm.advancing(tac, uid, in_melee=bool(t.get("so1_yield"))))
        if now and not t.get("so1_yield"):
            tac.log("PT1: %s yields to the stand-off advance (%s)" % (uid, _text(uid, t)))
        t["so1_yield"] = now
        return now
    except Exception as ex:  # noqa
        tac.log("PT1: yield check failed (%s: %s)" % (type(ex).__name__, ex))
        return False


def _groups(tac, st, foes, used, s):
    T, now, by, out = _T(), st["tick"], st["by_id"], []
    alive, fid = _alive_foes(tac, st), {e["id"]: e for e in foes}
    for uid, t in sorted(s["tasks"].items(), key=lambda kv: kv[1]["prio"]):
        if not t["group"] or t["status"] == "done":
            _ = t["status"] != "done" and field(tac) and freed(tac, st, uid)   # fix 18.11.: lock clocks run every tick
            continue
        u = by.get(uid)
        if u is None or not tac.alive(u) or u.get("routing"):
            _end(tac, uid, t, "the unit routs or is gone")
            continue
        cur = _advance(tac, st, uid, t, alive, now)
        if cur is None:
            continue
        x = fid.get(cur)
        if x is not None and t["started"] is None and (tac.contacts(u, [x]) or (
                t["kind"] != "hold_off" and u.get("range") and _d(_p(u), _p(x)) <= u["range"])):
            t["started"] = now
        PTC = sys.modules.get("twai_plancheck") or __import__("twai_plancheck")
        why = PTC.failed(tac, st, u, t, x, foes)
        if why:   # sanity layer (coordinator 18.11.): back to its role, Claude asked
            t["status"], t["failed"] = "done", why
            tac.log("PT1: %s failed (%s), back to its role, %s" % (_text(uid, t), why, "Claude asked" if PTC.ask(
                tac, st, uid, "%s failed: %s" % (cur, why)) else "Claude is told in the next briefing"))
            continue
        if uid in (tac.directives or {}):
            t["status"] = "directive"
            continue
        if uid in used:
            t["status"] = "held"     # an emergency or SU1 rescue holds it; PT2's check names the module
            continue
        why = emergency(tac, st, u)
        if why:
            t["status"] = "suspended (%s)" % why
            continue
        if _yields(tac, uid, t):   # PT1 fix 15.12.: the stand-off advance takes the unit, the task resumes afterwards
            t["status"] = "suspended (stand-off advance)"
            continue
        cav = u.get("kind") == "cav" or T.is_cav(tac.db.role_of(u))
        if not cav and tac.phase not in ("engage", "pursuit"):
            t["status"] = "waiting"
            continue
        if x is None:
            t["status"] = "waiting (target out of sight)"
            continue
        x = _unreachable(tac, st, uid, t, u, x, now)
        if x is None:
            continue
        g = AH.plan(tac, st, u, x, t, foes) if AH.ADV45_ON else None   # ADV45: missile hint (False) or rear job
        if g is not False:
            out.append(g or _group(tac, st, u, x, t, foes))
            used.add(uid)
            _mod5b().note(tac, uid, "PT1", out[-1], now)   # ARB5b: the plan task's job group for the resolver
        t["status"], t["emit"] = (AH.STATUS if g is not None else "running" if t["part"] == 1 else "then"), now
        t.setdefault("m0", u["men"])
    return out
