"""twai_spearsongen.py: SPG1 (game test 20261130_151845, battle 3: his general E1.1 stood 47 to 68 m in front of our
spears A1.6, A1.12 and A1.13 for a minute; only pila were thrown, the rider A1.4 fought him alone and cycled, Free flank
sent swordsmen and citizens, H2 sent one of them elsewhere, no spears went). Owner: spears are the right answer to a
mounted general; a mounted enemy general a few metres in front of our spears is attacked when the ratio is good; own
riders in melee get help; helpers do not leave and re-enter a fight; cavalry never frontal into spears. Switch SPG1_ON.
Field and unfortified settlement battles (twai_genescape.field: no walled siege), not while tac.hopeless.
1 Spears on his general (apply, late pass in Tactician.step after OS1): his mounted general that stands within
  SPG1_NEAR_M of our foot for SPG1_STAND_S, or touches an own unit, draws 1 to SPG1_MAX_N free spear, pike or hoplite
  units (twai_tactics.is_spear; not in melee, no other enemy within SPG1_FREE_M, within SPG1_REACH_M of him, no other
  enemy front on the straight way (within SPG1_PATH_M of it, not his escort beside him), ARB1 may take). The nearest
  first; a second one only when one is not enough. Local value (twai_gangpower: strength of the spears plus own units
  touching him against him and his units within SPG1_HELP_M, flank factor) must be SPG1_VALUE or more. Group
  "Spears on general SPG1 <uid>" (attack, run, halt on loss), claim class task. A job ends when he routs or is gone,
  stands beyond SPG1_END_M of the spear, after SPG1_MAX_S, at H1 level 4, or when the value drops under SPG1_END_VALUE.
2 Free flank (flank_pool) and H2b flank fill (prefer): spears first against riders. A spear unit takes a rider target
  when one is in its pool; a non-spear leaves a rider to an idle spear candidate within reach.
3 H2 (keeps): a single-unit helper ("Flank", "H2b flank", "Relief") on an enemy is not redirected while that enemy is a
  rider that still fights an own unit, or still fights an own rider.
4 A losing own rider falls back behind our spears (fallback, in apply): an own rider (no general, no elephant) touching
  an enemy rider, losing (H1 level SPG1_LOSE_LEVEL, or SPG1_LOSE_MEN men in 10 s and 1.5 times the losses of the
  enemies it touches), not slower than any rider it touches (ESC1: no back turned to a faster rider): it runs to
  SPG1_BEHIND_M behind the nearest own spear unit within SPG1_FALL_M, on the far side from the enemy ("Fall back SPG1
  <uid>", class emergency). Over at the point, after SPG1_FALL_S, or when the spears are gone; then SPG1_REST_S rest.
  CS1 fix k: never for a rider of a held CS1 commitment or of the pack (twai_cs1commit.holds); its end decides.
Never raises ("SPG1 error: ..." once per message). Logs: "SPG1: A1.13 attacks his general E1.1 (52 m from our foot
for 8 s, value 2.3)", "SPG1: no spears on E1.1 (value 1.1 under 1.5 with A1.12, A1.13)", "SPG1: A1.13 on E1.1 ends
(...)", "SPG1: A1.4 losing against E1.1 falls back behind the spears A1.13", "SPG1: Free flank leaves rider E1.1 to
the spears A1.13 (A1.11 is no spear)", "SPG1: H2 keeps A1.16 on E1.4 (in melee with our rider A1.4)"."""
import math
import sys

SPG1_ON = True
SPG1D_ON = True          # fix 06.12. (game test 20261206_000910 battle 2, owner rule PKW1 "no side jobs"): a PKW1 block
                         # member (hoplites too) never leaves the block for his general; spears outside the block as before
SPG1B_ON = True          # fix 02.12.2026 (game test 20261202_003728): pikes never attack his general (A1.2 left the
                         # pike block for E1.10); hoplites and spears as before
SPG1_NEAR_M = 80.0       # his general this close to our foot ...
SPG1_STAND_S = 8         # ... for this long (or in melee with an own unit) draws spears
SPG1_MAX_N = 2           # at most this many spear units on one general
SPG1_VALUE = 1.5         # local value needed to start (owner: power ratio decides)
KU_SPG1_ON = True        # KU1 fix 15.12.: the start bar (SPG1_VALUE) and the end bar (SPG1_END_VALUE) come from twai_judge (goal, kind), end = T - KU1_HYST; False = the constants
SPG1_END_VALUE = 1.0     # a running job ends under this value
SPG1_REACH_M = 120.0     # spear candidates within this of him
SPG1_FREE_M = 30.0       # a candidate with another enemy this close is not free
SPG1_PATH_M = 20.0       # another enemy this close to the straight way blocks it (unless it stands this close to him)
SPG1_HELP_M = 50.0       # his units this close to him count against the spears
SPG1_END_M = 100.0       # a job ends when he stands farther from the spear unit
SPG1C_ON = True          # fix 06.12. (game test 20261206_000910 B2, A1.6 started and ended 5 times in 5 s at 115 to
                         # 118 m): a candidate must stand SPG1C_BAND_M inside SPG1_END_M, so a new job never ends at once
SPG1C_BAND_M = 15.0
SPG1_MAX_S = 60          # a job ends after this long
SPG1_HOLD_S = 5          # claim time, refreshed every step
SPG1_LOSE_LEVEL = 3      # fallback: H1 level of a losing rider (wavering)
SPG1_LOSE_MEN = 3        # fallback: or this many men lost in 10 s ...
SPG1_LOSE_RATIO = 1.5    # ... and this many times the losses of the enemies it touches
SPG1_FALL_M = 200.0      # fallback: own spears within this of the rider
SPG1_BEHIND_M = 25.0     # fallback: the point this far behind the spears, far side from the enemy
SPG1_ARRIVE_M = 15.0     # fallback: over within this of the point
SPG1_FALL_S = 30         # fallback: over after this long
SPG1_REST_S = 20         # fallback: no new fallback for the rider this long after one ended

NAME = "Spears on general SPG1 %s"
FALL = "Fall back SPG1 %s"
HELPERS = ("Flank ", "H2b flank ", "Relief")
EXIT = ("Withdraw", "Retreat", "Last stand", "Hopeless cav", "General endgame", "Claude:")
PROTECT = EXIT + ("Guard general", "Relief SU1", "Fall back SPG1")   # never taken from these groups


from twai_unitq import mod_get as _mod


from twai_unitq import dist_xz as _d


from twai_unitq import alive as _alive


def _T(tac):
    return _mod("twai_genescape")._T(tac)


from twai_unitq import is_rider_lk as _rider


def _spear(tac, u):
    try:
        if u.get("kind") == "cav" or _rider(tac, u):
            return False
        return bool(_T(tac).is_spear(tac.db.get(u["type"]) or {}, tac.db.role_of(u)))
    except Exception:  # noqa
        return False


from twai_unitq import is_general as _gen
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _foot(tac, u):
    return not _rider(tac, u) and not _gen(tac, u) and tac.db.role_of(u) not in ("artillery", "elephant", "chariot")


def on(tac):
    try:
        return bool(SPG1_ON) and _mod("twai_genescape").field(tac) and not getattr(tac, "hopeless", False)
    except Exception:  # noqa
        return False


def _mem(tac, now):
    return _mem_tick(tac, "_spg1", now, lambda: {"tick": None, "near": {}, "jobs": {}, "fall": {}, "rest": {}, "said": {},
                                                 "err": set()})


def _err(tac, ex):
    msg = "%s: %s" % (type(ex).__name__, ex)
    try:
        m = tac.__dict__.setdefault("_spg1", {"tick": None, "near": {}, "jobs": {}, "fall": {}, "rest": {},
                                              "said": {}, "err": set()})
        if msg in m["err"]:
            return
        m["err"].add(msg)
        tac.log("SPG1 error: %s" % msg)
    except Exception:  # noqa
        pass


def _say(tac, key, text):
    try:
        m = tac.__dict__.get("_spg1") or {}
        s = m.setdefault("said", {})
        if s.get(key) != text:
            if len(s) > 200:
                s.clear()
            s[key] = text
            tac.log(text)
    except Exception:  # noqa
        pass


from twai_unitq import h1_level0 as _level


def _touch(u, units):
    return _mod("twai_noretreat").touching(u, units)


from twai_unitq import group_with as _holder   # P2b T15 M4
from twai_unitq import detach as _detach   # P2b B detach


def _put(tac, groups, uid, grp, cls_src, why, now, until):
    """uid out of every other group and into grp; the ARB1 claim (written only when ARB1 is active)."""
    _mod("twai_arb5b").note(tac, uid, cls_src, grp, now)   # ARB5b: SPG1's or SPG1f's job group for the resolver
    _detach(groups, uid, grp)
    if not any(x is grp for x in groups):
        groups.append(grp)
    try:
        _mod("twai_arbclaim").write(tac, uid, cls_src, why, now, until)
    except Exception:  # noqa
        pass


def _may(tac, uid, src, now):
    try:
        ACL = _mod("twai_arbclaim")
        return not getattr(ACL, "ARB1_ON", False) or ACL.may_take(tac, uid, src, now, log=True)
    except Exception:  # noqa
        return True


# ---------------------------------------------------------------- 1. spears on his general
def value(tac, mine, g, his):
    """Local value of the own units `mine` against his general g and his units `his` near him (1.0 = even)."""
    GP = _mod("twai_gangpower")
    hl = [e for e in his if e["id"] != g["id"]]
    if not mine:
        return 0.0
    return sum(GP.strength(tac, a, g, hl) for a in mine) * GP.flank_u(tac, mine, [g] + hl)


def _near_his(tac, g, foes):
    return [e for e in foes if e["id"] != g["id"] and _alive(e) and _d(e, g) <= SPG1_HELP_M]


def _blocked(u, g, foes):
    """Another enemy front on the straight way from u to g (his units beside him do not block)."""
    ax, az = u["x"], u["z"]
    dx, dz = g["x"] - ax, g["z"] - az
    ll = dx * dx + dz * dz
    if ll < 1.0:
        return None
    for f in foes:
        if f["id"] == g["id"] or not _alive(f) or _d(f, g) <= SPG1_PATH_M:
            continue
        t = ((f["x"] - ax) * dx + (f["z"] - az) * dz) / ll
        if 0.0 < t < 1.0 and math.hypot(ax + t * dx - f["x"], az + t * dz - f["z"]) <= SPG1_PATH_M:
            return f
    return None


def _in_block(tac, st, u):
    """SPG1d: u is a member of the last PKW1 block (twai_pikewall.block_ids; empty when that pass is old)."""
    try:
        return u["id"] in _mod("twai_pikewall").block_ids(tac, st)
    except Exception:  # noqa: BLE001
        return False


def _free(tac, st, groups, foes, u, g, now, used_job):
    if not _alive(u) or u["id"] in used_job or not _spear(tac, u):
        return False
    stay = (SPG1B_ON and _mod("twai_linekeep").is_pike(tac, u)) or (SPG1D_ON and _in_block(tac, st, u))
    if _mod("twai_bracefirst").exempt(tac, st, u, stay, "SPG1"):
        return False   # SPG1b: the pikes stay in the block; SPG1d: block members too; ARB7d: a braced unit waits
    if u["id"] in (getattr(tac, "withdrawn", None) or ()) or u["id"] in (getattr(tac, "retreating", None) or {}):
        return False
    reach = min(SPG1_REACH_M, SPG1_END_M - SPG1C_BAND_M) if SPG1C_ON else SPG1_REACH_M   # SPG1c: no start/end flip
    if _touch(u, foes) or _d(u, g) > reach:
        return False
    if any(e["id"] != g["id"] and _alive(e) and _d(e, u) <= SPG1_FREE_M and _d(e, g) > SPG1_HELP_M for e in foes):
        return False
    hn = str((_holder(groups, u["id"]) or {}).get("name") or "")
    return not hn.startswith(PROTECT)


def _end_why(tac, st, foes, uid, j, now):
    by = st["by_id"]
    u, g = by.get(uid), by.get(j["gid"])
    if not _alive(u):
        return "routs or is gone"
    if not _alive(g) or g.get("visible") is False:
        return "%s routs or is gone" % j["gid"]
    if _d(u, g) > SPG1_END_M:
        return "%s %.0f m away" % (g["id"], _d(u, g))
    if now - j["t0"] > SPG1_MAX_S:
        return "%d s" % SPG1_MAX_S
    if _level(tac, uid) >= 4:
        return "H1 level 4"
    return None


def _generals(tac, st, groups, foes, own, m, now):
    by = st["by_id"]
    for uid, j in list(m["jobs"].items()):
        why = _end_why(tac, st, foes, uid, j, now)
        hn = str((_holder(groups, uid) or {}).get("name") or "")
        if why is None and hn.startswith(PROTECT) and not hn.startswith(NAME % ""):
            why = "taken by %s" % hn
        if why is None:
            g = by[j["gid"]]
            mates = [by[k] for k, x in m["jobs"].items() if x["gid"] == g["id"] and _alive(by.get(k))]
            mates += [a for a in own if a["id"] not in m["jobs"] and _touch(g, [a])]
            v = value(tac, mates, g, _near_his(tac, g, foes))
            end = _bar(tac, st, mates[0] if mates else g, g, own, SPG1_END_VALUE, True)   # KU1 fix 15.12.: T - KU1_HYST live
            if v < end:
                why = "value %.1f under %.1f" % (v, end)
        if why:
            m["jobs"].pop(uid, None)
            tac.log("SPG1: %s on %s ends (%s)" % (uid, j["gid"], why))
    for g in [e for e in foes if _gen(tac, e) and _rider(tac, e) and _alive(e) and e.get("visible") is not False]:
        gid = g["id"]
        foot = [a for a in own if _foot(tac, a) and _d(a, g) <= SPG1_NEAR_M]
        melee = [a for a in own if _touch(g, [a])]
        if foot:
            m["near"].setdefault(gid, now)
        else:
            m["near"].pop(gid, None)
        stood = now - m["near"][gid] if gid in m["near"] else -1
        mine = [k for k, x in m["jobs"].items() if x["gid"] == gid]
        trig = melee or stood >= SPG1_STAND_S
        if trig and len(mine) < SPG1_MAX_N:
            _pick(tac, st, groups, foes, own, m, g, mine, melee, foot, stood, now)
        for uid in [k for k, x in m["jobs"].items() if x["gid"] == gid]:
            grp = {"name": NAME % uid, "units": [uid], "task": "attack", "target": gid, "run": True,
                   "on_target_lost": "halt"}
            _put(tac, groups, uid, grp, "SPG1", "spears on his general %s" % gid, now, now + SPG1_HOLD_S)
            tac.notes[uid] = "SPG1: spears attack his general %s" % gid


def _bar(tac, st, u, g, own, old, keep=False):
    """The value bar on his general: the constant old, or (KU1 fix 15.12., KU_SPG1_ON, twai_judge live) T of the goal for
    the kind of u against g (keep: T - KU1_HYST, the running job)."""
    KU = __import__("twai_judge")
    if not KU.is_live(KU_SPG1_ON):
        return old
    return KU.bar(tac, KU.kind_of(tac, st, u, g, False, own), keep=keep, old=old, on=KU_SPG1_ON)


def _ku1(tac, st, u, g, v, go, own, old_go=None):
    """W2.1 KU1 shadow: the first spear unit against his general with the value of the pick and SPG1's answer (spears go,
    against SPG1_VALUE). Shadow: changes nothing. KU1 fix 15.12.: live, it counts the answer used (the bars above)
    beside the old one (old_go: SPG1_VALUE's)."""
    try:
        KU = __import__("twai_judge")
        KU.record(tac, st, "SPG1", u, g, KU.kind_of(tac, st, u, g, False, own), v, go,
                  go if old_go is None or not KU.is_live(KU_SPG1_ON) else old_go, SPG1_VALUE, on=KU_SPG1_ON)
    except Exception as e:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e)


def _pick(tac, st, groups, foes, own, m, g, mine, melee, foot, stood, now):
    by = st["by_id"]
    gid = g["id"]
    busy = set(m["jobs"])
    cands = sorted([a for a in own if _free(tac, st, groups, foes, a, g, now, busy)], key=lambda a: (_d(a, g), a["id"]))
    cands = [a for a in cands if _blocked(a, g, foes) is None]
    if not cands:
        _say(tac, ("none", gid), "SPG1: no free spears for his general %s" % gid)
        return
    his = _near_his(tac, g, foes)
    base = [by[k] for k in mine if k in by] + [a for a in melee if a["id"] not in mine]
    take, v = None, 0.0
    bar = _bar(tac, st, cands[0], g, own, SPG1_VALUE)   # KU1 fix 15.12.: KU1's bar (live), else SPG1_VALUE
    if base and value(tac, base, g, his) >= bar:
        return                                        # the spears already on him are enough: no second unit
    for n in range(1, SPG1_MAX_N - len(mine) + 1):
        pick = cands[:n]
        if len(pick) < n:
            break
        v = value(tac, base + pick, g, his)
        if v >= bar:
            take = pick
            break
    if v > 0.0:   # W2.1: KU1 record (v 0: no value was measured); the old answer is the constant's
        _ku1(tac, st, (take or cands)[0], g, v, take is not None, own, v >= SPG1_VALUE)
    if take is None:
        _say(tac, ("low", gid), "SPG1: no spears on %s (value %.1f under %.1f with %s)" % (
            gid, v, bar, ", ".join(a["id"] for a in cands[:SPG1_MAX_N - len(mine)])))
        return
    why = ("in melee with %s" % melee[0]["id"]) if melee else (
        "%.0f m from our foot for %d s" % (min(_d(a, g) for a in foot), stood))
    for a in take:
        if not _may(tac, a["id"], "SPG1", now):
            continue
        m["jobs"][a["id"]] = {"gid": gid, "t0": now}
        tac.log("SPG1: %s attacks his general %s (%s, value %.1f)" % (a["id"], gid, why, v))
    m["said"].pop(("low", gid), None)
    m["said"].pop(("none", gid), None)


# ---------------------------------------------------------------- 4. a losing rider falls back behind the spears
def _losing(tac, u, touch, now):
    if _level(tac, u["id"]) >= SPG1_LOSE_LEVEL:
        return True
    try:
        mine = tac.losses(u["id"], now, 10)
        theirs = sum(tac.losses(e["id"], now, 10) for e in touch)
    except Exception:  # noqa
        return False
    return mine >= SPG1_LOSE_MEN and mine >= SPG1_LOSE_RATIO * max(theirs, 1)


def _point(s, e):
    dx, dz = s["x"] - e["x"], s["z"] - e["z"]
    ll = math.hypot(dx, dz) or 1.0
    return (s["x"] + dx / ll * SPG1_BEHIND_M, s["z"] + dz / ll * SPG1_BEHIND_M)


def _held(tac, uid, now):
    """CS1 fix k: True when rider uid is in a held CS1 commitment or in the rider pack (the commitment's end pulls all
    out together). Never raises."""
    try:
        return bool(_mod("twai_cs1commit").holds(tac, uid, now))
    except Exception:  # noqa
        return False


def _fallback(tac, st, groups, foes, own, m, now):
    by = st["by_id"]
    NR = _mod("twai_noretreat")
    for uid, j in list(m["fall"].items()):
        u, s, e = by.get(uid), by.get(j["sid"]), by.get(j["eid"])
        why = None
        if not _alive(u):
            why = "routs or is gone"
        elif not _alive(s):
            why = "the spears %s are gone" % j["sid"]
        elif now - j["t0"] > SPG1_FALL_S:
            why = "%d s" % SPG1_FALL_S
        elif _held(tac, uid, now):
            why = "held by the CS1 commitment"   # CS1 fix k: the commitment decides, not this fall back
        else:
            p = _point(s, e if _alive(e) else u)
            if math.hypot(u["x"] - p[0], u["z"] - p[1]) <= SPG1_ARRIVE_M:
                why = "behind the spears"
        if why:
            m["fall"].pop(uid, None)
            m["rest"][uid] = now
            tac.log("SPG1: %s fall back over (%s)" % (uid, why))
    for u in own:
        uid = u["id"]
        if uid in m["fall"] or u.get("kind") != "cav" or _gen(tac, u) or not _rider(tac, u) \
                or tac.db.role_of(u) in ("elephant", "chariot") or now - m["rest"].get(uid, -10 ** 9) < SPG1_REST_S:
            continue
        touch = [e for e in _touch(u, foes) if _alive(e)]
        riders = [e for e in touch if _rider(tac, e)]
        if not riders or not _losing(tac, u, touch, now):
            continue
        su = NR.speed(tac, u) or 0.0
        if any((NR.speed(tac, e) or 0.0) > su for e in riders):
            continue                                       # ESC1: no back turned to a faster rider
        sp = [a for a in own if _spear(tac, a) and _alive(a) and _d(a, u) <= SPG1_FALL_M]
        if not sp:
            continue
        e = min(riders, key=lambda x: _d(x, u))
        s = min(sp, key=lambda a: (_d(a, u), a["id"]))
        hn = str((_holder(groups, uid) or {}).get("name") or "")
        if hn.startswith(EXIT) or not _may(tac, uid, "SPG1f", now):
            continue
        if _held(tac, uid, now):   # CS1 fix k: a rider of a held commitment or of the pack leaves only with its end
            _say(tac, "held" + uid, "SPG1: %s losing against %s stays: held by the CS1 commitment" % (uid, e["id"]))
            continue
        m["fall"][uid] = {"sid": s["id"], "eid": e["id"], "t0": now}
        tac.log("SPG1: %s losing against %s falls back behind the spears %s" % (uid, e["id"], s["id"]))
        _mod("twai_cavbreak").note_exit(tac, uid, [x["id"] for x in riders], now)   # BK2: no straight re-charge
    for uid, j in m["fall"].items():
        u, s, e = by[uid], by[j["sid"]], by.get(j["eid"])
        p = _point(s, e if _alive(e) else u)
        p = _mod("twai_cavexit").exit_to(tac, st, u, foes, p, now, "SPG1")   # CX1: in contact, the one exit point
        grp = {"name": FALL % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "run": True,
               "shape": "free", "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "free_form": True}
        _put(tac, groups, uid, grp, "SPG1f", "losing rider behind the spears %s" % j["sid"], now, now + SPG1_HOLD_S)
        tac.notes[uid] = "SPG1: falls back behind the spears %s" % j["sid"]


def apply(tac, st, groups, foes):
    """Late pass in Tactician.step (after OS1): spears on his general, losing riders behind the spears. Changes groups
    in place. Never raises."""
    if not SPG1_ON:
        return
    try:
        if not on(tac) or st.get("phase") not in (None, "battle"):
            return
        now = st["tick"]
        m = _mem(tac, now)
        own = tac.own(st)
        _fallback(tac, st, groups, foes, own, m, now)
        _generals(tac, st, groups, foes, own, m, now)
    except Exception as ex:  # a running battle must not stop because of one rule
        _err(tac, ex)


# ---------------------------------------------------------------- 2./3. Free flank, H2b and H2 hooks
def flank_pool(tac, st, u, pool, cands, used):
    """Free flank hook: spears take riders first; a non-spear leaves a rider to an idle spear candidate. Never raises."""
    if not SPG1_ON:
        return pool
    try:
        if not on(tac):
            return pool
        riders = [e for e in pool if _rider(tac, e)]
        if not riders:
            return pool
        if _spear(tac, u):
            return riders
        foes = [e for e in tac.foes(st)]
        reach = float(getattr(_T(tac), "FREE_REACH_M", 260.0))
        out = []
        for e in pool:
            s = None
            if e in riders:
                s = next((a for a in cands if a["id"] != u["id"] and a["id"] not in used and _alive(a)
                          and _spear(tac, a) and not _touch(a, foes) and _d(a, e) <= reach), None)
            if s is None:
                out.append(e)
            else:
                _say(tac, ("ff", u["id"], e["id"]), "SPG1: Free flank leaves rider %s to the spears %s (%s is no spear)"
                     % (e["id"], s["id"], u["id"]))
        return out
    except Exception as ex:  # noqa
        _err(tac, ex)
        return pool


def prefer(tac, pool, e):
    """H2b flank fill hook: against a rider only spear units when the pool holds any. Never raises."""
    if not SPG1_ON:
        return pool
    try:
        if not on(tac) or not _rider(tac, e):
            return pool
        sp = [r for r in pool if _spear(tac, r[0])]
        return sp or pool
    except Exception as ex:  # noqa
        _err(tac, ex)
        return pool


def keeps(tac, st, g):
    """H2 hook: True when the helper group g must not be redirected (its enemy is a rider that still fights an own
    unit, or still fights an own rider). Never raises."""
    if not SPG1_ON:
        return False
    try:
        nm = str(g.get("name") or "")
        if not nm.startswith(HELPERS) or len(g.get("units") or ()) != 1 or not on(tac):
            return False
        by = st["by_id"]
        e = by.get(g.get("target") or "")
        if not _alive(e):
            return False
        own = [a for a in tac.own(st) if a["id"] != g["units"][0]]
        fights = [a for a in own if _touch(e, [a])]
        if not fights:
            return False
        rider = next((a for a in fights if _rider(tac, a)), None)
        if not _rider(tac, e) and rider is None:
            return False
        _say(tac, ("h2", g["units"][0], e["id"]), "SPG1: H2 keeps %s on %s (%s)" % (
            g["units"][0], e["id"], ("in melee with our rider %s" % rider["id"]) if rider else
            "the rider fights %s" % fights[0]["id"]))
        return True
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False
