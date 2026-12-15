"""twai_missileduel.py - MD1 (owner 19.11., Entscheidungen_MissileCav F1 and F1a, session 20261119_100650): a missile
rider breaks off a missile duel early, judged by losses relative to the men at the duel start.

Finding (battle 2, 10:20:39 to 10:21:03): the javelin riders A1.5 (75 men) stood in SK1's fire attack against the
skirmishers E1.4 (132 men) and lost 75 -> 56 men; only PT1's 25 % rule (twai_plancheck, own losses alone) ended the
task. No module compared the losses of both sides. Owner F1: avoid a duel with a stronger missile unit (men, stats,
men lost per time). F1a: duel losses count relative to the men at the duel start (10 of 120 is less bad than 10 of 60).
A duel: an own missile rider (twai_skirmevade.not_rider) and the enemy shooters, foot or cavalry (missile role,
ammunition, not in melee), that can shoot it (range + MD_PAD_M). F1b: both sides as groups: the rider plus own shooters
(foot or cavalry) that can shoot one of those enemy shooters. The record keeps the men of every member at its start.
1. Measured (F1a): over a sliding window (MD_WINDOW_S, never before the duel start) own share = men lost / men at the
   start, summed over the own group, enemy share the same over the enemy shooters. Window and first
   judgement at least one reload of every side + MD_RELOAD_PAD_S (no verdict on the first volley). After that the
   duel is lost when the own share is at least MD_MIN_FRAC and above MD_RATIO x the enemy share.
2. Forecast (F1, MD_FC_ON): at the duel start, the loss share per second from unit data (men, accuracy, missile
   damage, ap, reload against armour, shield block, hp), both groups; the rider avoids the duel at once when the own
   group's share is MD_FC_R times the enemy's or more (the rider counts even before it is in its own range).
Lost or avoided: the shooters are banned for MD_BAN_S. threat() gives SV1 the nearest banned shooter while the rider is
within its range + MD_CLEAR_M: SV1's evade (S4 target, at a run, also during SK1's fire attack) takes it out of range
and back out again if a task leads it in. lost() makes PT1 (twai_plancheck.failed) end a task made before the loss:
back to its role, Claude asked. Hooks: twai_skirmevade._apply (judge, threat), twai_plancheck.failed (lost).
Never raises (SV.apply catches). Log lines start with "MD1:".
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

MD1_ON = True              # MD1 (owner 19.11. F1, F1a): missile duels judged by relative losses (False = as before)

MD_WINDOW_S = 10           # losses compared over this sliding window (never before the duel start)
MD_MIN_S = 4               # a duel is judged only after this long ...
MD_RELOAD_PAD_S = 1        # ... and after the longest reload of the rider and its shooters + this (unit data)
MD_MIN_FRAC = 0.04         # ... and when the rider lost at least this share of its men at the duel start in the window
MD_RATIO = 1.0             # lost when the own share is above the enemy share x this (owner F1a: relatively more)
MD_FC_ON = True            # owner F1: a duel against clearly stronger shooters is avoided at its start (forecast)
MD_FC_R = 1.5              # ... own forecast loss share per second at least this many times the enemy's
MD_PAD_M = 10.0            # mutual range: each side's range + this
MD_GAP_S = 5               # a duel ends after this long without mutual range
MD_BAN_S = 30              # after a lost or avoided duel its shooters stay banned this long ...
MD_CLEAR_M = 15.0          # ... and the rider keeps out of their range + this (+ MD_PAD_M while it evades)
SHOOTER_ROLES = ("missile_inf", "missile_cav", "javelin_inf")


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _SV():
    return sys.modules.get("twai_skirmevade") or __import__("twai_skirmevade")


from twai_unitq import xz_pos as _p


from twai_unitq import dist_pt as _d
from twai_unitq import db_range   # owner 12.12.: the database range counts first
from twai_unitq import mem_get as _mem_get   # P2b B mem


def _mem(tac):
    return _mem_get(tac, "_md1", lambda: {"duel": {}, "lost": {}, "ban": {}, "said": {}})


def _rng(tac, u):
    """Missile range (unit data first, owner 12.12., else state field "range"), 0 when none."""
    try:
        r = db_range(tac.db, u) or float(u.get("range") or 0)
        return r if r > 0 else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _reload(tac, u):
    """Seconds between two volleys from the unit data (missile reload), 0 when unknown."""
    try:
        return float(((tac.db.get(u.get("type")) or {}).get("missile") or {}).get("reload") or 0)
    except Exception:  # noqa: BLE001
        return 0.0


def _men_at(tac, uid, t, now_men):
    """Men of uid at tick t from tac.hist (the last entry at or before t), else now_men."""
    best = None
    for tt, m in (getattr(tac, "hist", None) or {}).get(uid) or ():
        if tt <= t:
            best = m
    return now_men if best is None else best


def _shooter(tac, x):
    """x is a shooter: missile role (foot or cavalry), ammunition left, a range."""
    try:
        role = tac.db.role_of(x)
    except Exception:  # noqa: BLE001
        role = None
    a = x.get("ammo")
    return role in SHOOTER_ROLES and not (a is not None and float(a) <= 0) and _rng(tac, x) > 0


def _free(x, others):
    T = _T()
    return (x.get("men") or 0) > 0 and not TRIP.rt(x, "T01-333", "twai_missileduel._free") and x.get("visible") is not False and not any(
        _d(_p(x), _p(o)) < T.CONTACT for o in others)


def shooters(tac, st, u, foes):
    """Enemy shooters (foot or cavalry, F1b) that can shoot rider u: range + MD_PAD_M, not in melee with own units."""
    own = [x for x in tac.own(st) if x["id"] != u["id"]]
    return [e for e in foes or () if e.get("side") == "E" and _free(e, own) and _shooter(tac, e)
            and _d(_p(u), _p(e)) <= _rng(tac, e) + MD_PAD_M]


def partners(tac, st, u, shots, foes):
    """F1b: own shooters (foot or cavalry) besides u that shoot one of the duel's enemy shooters (range + MD_PAD_M),
    not in melee."""
    return [x for x in tac.own(st) if x["id"] != u["id"] and _free(x, foes or ()) and _shooter(tac, x)
            and any(_d(_p(x), _p(e)) <= _rng(tac, x) + MD_PAD_M for e in shots)]


def rate(tac, a, b):
    """Rough men of b that a's missiles kill per second (unit data: accuracy, missile damage, ap and reload of a;
    armour, shield block and hp of b)."""
    da, dbb = tac.db.get(a.get("type")) or {}, tac.db.get(b.get("type")) or {}
    m = da.get("missile") or {}
    acc = float(da.get("accuracy") or 20.0) / 100.0
    hp = max(float(dbb.get("hp") or 100.0), 1.0)
    dmg = float(m.get("damage") or 0.0) * max(0.2, 1.0 - float(dbb.get("armour") or 0.0) / 100.0) + float(
        m.get("ap") or 0.0)
    block = 1.0 - 0.5 * float(dbb.get("shield_block") or 0.0) / 100.0
    return (a.get("men") or 0) * acc * min(1.0, dmg / hp) * block / max(float(m.get("reload") or 10.0), 1.0)


def forecast(tac, u, team, shots):
    """(own share per second, enemy share per second) at the duel start, both sides as groups (F1b): every enemy
    shooter on u over the men of the own group; every own shooter on its nearest enemy shooter over their men."""
    own = sum(rate(tac, e, u) for e in shots) / float(max(1, sum(x.get("men") or 0 for x in team)))
    hit = sum(rate(tac, x, min(shots, key=lambda e: _d(_p(e), _p(x)))) for x in team)
    return own, hit / float(max(1, sum(e.get("men") or 0 for e in shots)))


def _say(tac, key, text):
    m = _mem(tac)
    if key not in m["said"]:
        m["said"][key] = True
        _ulog(tac, text)   # P2b T17 M1


def _lose(tac, u, shots, now, text):
    m, uid = _mem(tac), u["id"]
    m["lost"][uid] = {"t": now, "text": text, "e": [e["id"] for e in shots]}
    m["ban"].setdefault(uid, {}).update({e["id"]: now + MD_BAN_S for e in shots})
    m["duel"].pop(uid, None)
    _say(tac, ("lost", uid, now), "MD1: %s %s: breaks off at a run, out of their range, banned %d s" % (
        uid, text, MD_BAN_S))


def _share(tac, rec, ids, ws, by):
    """Men lost since ws (each from its own start in the duel) over the men at its start, summed over ids."""
    lost = sum(max(0, _men_at(tac, i, max(ws, rec["s0"][i]), (by.get(i) or {}).get("men") or 0)
                   - ((by.get(i) or {}).get("men") or 0)) for i in ids)
    return lost / float(sum(rec["m0"][i] for i in ids) or 1)


def judge(tac, st, u, foes, now):
    """SV1 per rider outside a contact task: keeps the duel record of u and its partners and judges it (F1, F1a,
    F1b: both sides as groups; lost: ban, log)."""
    m, uid = _mem(tac), u["id"]
    rec = m["duel"].get(uid)
    if rec is not None and now - rec["seen"] > SPD.window(tac, MD_GAP_S):   # SPD1
        m["duel"].pop(uid, None)   # the duel ended (nobody shot at the rider for a while): a new one starts fresh
        rec = None
    ban = m["ban"].get(uid) or {}
    shots = [e for e in shooters(tac, st, u, foes) if ban.get(e["id"], -1) < now]
    if not shots:
        return
    team = [u] + partners(tac, st, u, shots, foes)
    names = "%s with %s" % ("+".join(x["id"] for x in team), "+".join(e["id"] for e in shots))
    if rec is None:
        rec = m["duel"][uid] = {"t0": now, "seen": now, "m0": {}, "s0": {}, "own": set()}
        if MD_FC_ON:
            own, their = forecast(tac, u, team, shots)
            if own >= MD_FC_R * max(their, 1e-9):
                _lose(tac, u, shots, now, "avoids the missile duel of %s: forecast loss share %.1f x theirs (%d men "
                      "against %d)" % (names, own / max(their, 1e-9), sum(x["men"] for x in team),
                                       sum(e["men"] for e in shots)))
                return
    rec["seen"] = now
    for x in team + shots:
        if x["id"] not in rec["m0"]:
            rec["m0"][x["id"]], rec["s0"][x["id"]] = max(x["men"], 1), now
    rec["own"] |= {x["id"] for x in team}
    need = max([MD_MIN_S] + [_reload(tac, x) + MD_RELOAD_PAD_S for x in team + shots])
    if now - rec["t0"] < need:
        return
    ws, by = max(rec["t0"], now - max(MD_WINDOW_S, need)), dict(st.get("by_id") or {}, **{uid: u})
    own = _share(tac, rec, sorted(rec["own"]), ws, by)
    their = _share(tac, rec, [i for i in rec["m0"] if i not in rec["own"]], ws, by)
    if own >= MD_MIN_FRAC and own > MD_RATIO * their:
        _lose(tac, u, shots, now, "lost the missile duel of %s: %d %% of their men in %d s against %d %% of the "
              "enemy's (relative to the men at the duel start)" % (names, round(100 * own), now - ws,
                                                                    round(100 * their)))


def threat(tac, st, u, foes, now, keep=False):
    """SV1: (shooter, distance, why, True) for the nearest banned shooter while u is within its range + MD_CLEAR_M,
    else None. A banned shooter that routs, dies or has no ammunition is dropped."""
    ban = (_mem(tac)["ban"]).get(u["id"]) or {}
    by, best = st.get("by_id") or {}, None
    for eid, until in list(ban.items()):
        e = by.get(eid)
        a = (e or {}).get("ammo")
        if until < now or e is None or e.get("routing") or (e.get("men") or 0) <= 0 or (a is not None and a <= 0):
            ban.pop(eid, None)
            continue
        d = _d(_p(u), _p(e))
        if d <= _rng(tac, e) + MD_CLEAR_M + (MD_PAD_M if keep else 0.0) and (best is None or d < best[1]):
            best = (e, d, "missile duel given up, out of the range of %s (%.0f m)" % (eid, _rng(tac, e)), True)
    return best


def lost(tac, uid, t):
    """twai_plancheck.failed: text when rider uid lost or avoided a missile duel at or after the creation (t0, else the
    start) of its plan task t, else None. The duel often starts before PT1's "started" (mutual range + MD_PAD_M)."""
    t = t or {}
    since = t.get("t0") if t.get("t0") is not None else t.get("started")
    if not MD1_ON or since is None:
        return None
    rec = (_mem(tac)["lost"]).get(uid)
    return rec["text"] if rec and rec["t"] >= since else None
