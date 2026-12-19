"""twai_support.py: SU1, support where the fight is most likely lost (owner rules 17.11., switch twai_tactics.SU1_ON).
A third unit steps in EARLY when the player starts to flank one of ours; spots are served by urgency; one helper, one
job (lock); the general covers when nobody is in time and at once strikes a flanker of own cavalry in the rear; H4
pays late_cost. Field battles only (hooks after the siege branches), engage or pursuit, not hopeless. Never raises."""
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_faceflank as FFL
import twai_flankrule as FL   # FL1b (switch FL.FL1B_ON): pikes and hoplites are no helpers
import twai_farfoes as FE
import twai_front2 as F2
import twai_gangpower as GP
import twai_genplus as GNP, twai_plantask as PTX   # GN1: rule c, faster fleeing target; PT1: plan locks, cover gate
import twai_cmdhelp as CMDH   # CMD5a: the loan book refuses lent units, covers, cores, resting units
import twai_cmdassign as CA   # CMD5b: the commander orders requests, confirms, swaps, denies and re-routes helpers
import twai_genstrike as GS
import twai_ridehold as CPP   # CPP1: no SU1 general strike while his GEN3 strike runs
import twai_noretreat as NR
import twai_relief2 as R2
import twai_spearguard as SPG
import twai_strikelane as SL   # GS1: a free strike side, no lane through own units
import twai_genrider as RG   # SU1g: the general covers a losing own rider (RG.SU1G_ON)
import twai_su1reinf as RF   # SU1 reinforce: the general reinforces a losing own line unit from behind (SU1_REINFORCE_ON)
from twai_unitq import db_range   # owner 12.12.: the database range counts first

SU1_FRONT_DEG, SU1_REAR_DEG = 60.0, 120.0   # contact sectors off the facing: front < 60 deg, sides, rear > 120 deg
SU1_WRAP_OVER, SU1_WRAP_MEN, SU1_NEIGH_M = 0.25, 1.2, 15.0   # neighbour: near edge within w/2 + 15 m, abreast
SU1_FIRE_M = 10.0         # fire: an enemy missile unit out of melee with the unit within its range + this
# flanker: closing speed (m/s, motion over SPAN s), heading cone, ticks in a row, contact distance, missile extra range
SU1_CLOSE_MS, SU1_SPAN_S, SU1_HEAD_DEG, SU1_SEEN_N, SU1_HIT_M, SU1_MISSILE_M = 0.4, 3, 45.0, 2, 25.0, 30.0
# time left: loss window and floor (men/s), H1 rout score and rise floor (/s), envelopment clock (s), minimum
SU1_LOSS_S, SU1_LOSS_MIN, SU1_BREAK_S, SU1_DS_MIN, SU1_ENV_T, SU1_T_MIN = 10, 0.1, 90, 0.5, 20.0, 3.0
SU1_TLEFT_CAP = 20.0      # served: a flanker hitting within this, or wrap / 2+ sides / rear with t_break within this
SU1_SHARE_K, SU1_CAVFOOT_K = 1.2, 1.3   # stake factors: shared enemy, cavalry in melee with foot
HELPER_ROLES = ("melee_inf", "spear_inf", "pike_inf", "shock_cav", "melee_cav", "missile_cav")
MISSILE_ROLES = ("missile_inf", "missile_cav", "javelin_inf")
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
SU1_FAT_MAX, SU1_MEN_MIN, SU1_LEVEL_MAX, SU1_FRONT_FREE_M = 3.0, 0.5, 3, 60.0   # helper: fatigue, men, H1, front free
SU1_RUN_K, SU1_LANE_M, SU1_DOGLEG_M = 0.8, 40.0, 45.0   # eta = route / (speed_run x 0.8); lane and dogleg
SU1_FLANK_SLACK, SU1_RELIEF_SLACK = 5.0, 3.0            # in time: eta <= t_hit + 5, eta <= t_left - 3
SU1_FAT_S, SU1_RESERVE_S, SU1_ESCORT_S, SU1_CAV_PREF_S = 10.0, 15.0, 20.0, 10.0   # cost terms (s)
SU1_ESCORT_CAV_M = 150.0  # escort cost while free enemy shock cavalry is this close to the general
SU1_GANG_MIN, SU1_MATE_M = 0.8, 35.0   # gang power ratio of helper plus mates within 35 m of the target
SU1_CALM_S, SU1_CALM_R, SU1_IDLE_S, SU1_ABORT_LEVEL, SU1_KEEP_M = 8, 1.3, 90, 4, 40.0   # job ends
SU1_GEN_MEN, SU1_GEN_END_MEN, SU1_GEN_S, SU1_GEN_REACH_S = 0.5, 0.4, 45, 32.0   # start, end, time, reach (game: 31 s)
SU1_GEN_REST_S, SU1_GEN_FREE_S, SU1_GEN_GANG = 30, 15, 1.0   # rest after a strike, "covered unit free" from, gang ratio
SU1_GEN_SLACK_S = 20.0    # late-spot cover only when the general arrives by t_left + this (rule 4 for him too)
SU1_GEN_GAIN = 0.6        # after SU1_GEN_FREE_S the general must have closed to this share of the start distance
SU1_LATE_COST, SU1_SAY_GAP_S, INF = 100.0, 10, 1e9
# SU1 fix 14.12. (owner game test 20261214_005304, 01:30:45/46): GEN3 ended its strike on E1.5 because the free enemy
# rider E1.1 would catch the general on his way back; one tick later SU1 started the same strike on E1.5 (SU1 checked
# neither GEN3's rider timing nor H5's enemy foot on the way), GS1 took the shortest side past the bound E1.3 and the
# spears E1.6. Now a new SU1 general strike (not SU1g) must pass GEN3's rider timing (twai_genrear.timing), and the
# first side whose way is clear of enemy foot (twai_genstrike.way_side, H5's check) goes to GS1 (prefer_side); with
# every way blocked SU1 still strikes (a flanked own unit needs him in the scrum) by GS1's shortest free side.
SU1_GATE_ON = True        # False = SU1 starts its general strike exactly as before
# SU1 fix 15.12. (owner 15.12., players: "the general stays completely uninvolved", scene bank Mixes_1412 finding 3: general
# idle 237 to 382 s in the attack scenes, melee 0 in four): a holding player opens neither a flanked own rider nor an H4
# spot, so SU1 never struck. Now, in an EVEN line fight (army stats ratio between twai_posture.DEFEND_AT and ATTACK_AT, at
# least SU1_EVEN_LINE_N own foot units in melee with enemy foot) the general strikes the bound enemy foot unit whose own
# opponents are losing (GP strength under SU1_EVEN_LOSE_R, the worst first) when GEN3's gates hold (twai_genrear._gen_why,
# _cand_why: radius, free spears, a free GS1 side), GEN3's rider timing holds (twai_genrear.timing) and a GS1 side is clear
# of enemy foot AND of free enemy riders (way_side strict). Last pick after the flanked rider, the H4 spot and SU1g.
SU1_EVEN_ON = True        # False = no strike in an even line fight (as before)
SU1_EVEN_LINE_N = 2       # own foot units in melee with enemy foot that make a line fight
SU1_EVEN_LOSE_R = 1.0     # the own units on the bound enemy are worth less than this of it (GP strength, 1.0 = even)
SU1_EVEN_TRY_N = 3        # candidates (worst fight first) that ask GEN3's gates, a clean side and the timing per tick
SU1_EVEN_FOOT = ("melee_inf", "spear_inf", "pike_inf")   # the line fight units of both sides
# SU1 fix 15.12. (owner 15.12.): the strike above never fires in a continuous line (every side passes enemy foot, a free rider
# vetoes the timing). When every strike candidate is vetoed the general REINFORCES THE LINE instead: he joins the melee of the
# worst losing own foot unit from behind it, on the same enemy (twai_su1reinf: way behind the own line, the CMD4c danger guard,
# GE1 and the worn rules; he leaves when the unit routs, the line wins or the guard fires). Safety stays first.
SU1_REINFORCE_ON = True   # False = no reinforce, the general stays out of the even line fight as before

_p = lambda u: (u["x"], u["z"])   # noqa: E731
_d = lambda a, b: math.hypot(a["x"] - b["x"], a["z"] - b["z"])   # noqa: E731
_csp = lambda: __import__("twai_cavspear")   # noqa: E731 (SP2 fix 15.12.: the one spear gate, lazy: no import order change)
_T = lambda tac: sys.modules[type(tac).__module__]   # noqa: E731 (twai_tactics without an import cycle)
_alive = lambda u: u is not None and R2._alive(u)   # noqa: E731
_cav = lambda tac, u: R2._role(tac, u) in CAV_ROLES or u.get("kind") == "cav"   # noqa: E731
_h1 = lambda tac, what, uid: getattr(getattr(tac, "h1", None), what, lambda _: None)(uid)   # noqa: E731 (None: no H1)


def _shot(tac, e):   # range of an enemy missile unit with ammunition (json, state, else 150 m), 0 for others
    if R2._role(tac, e) not in MISSILE_ROLES and e.get("kind") != "ranged" or e.get("ammo", 1) == 0:
        return 0.0
    try:
        r = db_range(tac.db, e) or e.get("range")
    except Exception:  # noqa
        r = None
    return float(r or GS.H5_MISSILE_M)


def _rel(u, q):   # (forward, right) of q in u's facing frame, None without a bearing
    r, dx, dz = math.radians(u.get("bearing") or 0.0), q["x"] - u["x"], q["z"] - u["z"]
    s, c = math.sin(r), math.cos(r)
    return None if u.get("bearing") is None else (dx * s + dz * c, dx * c - dz * s)


def _closing(tac, x, u):   # (closing speed m/s, heading deviation deg) of x on u
    mv, b = tac.motion(x["id"], SU1_SPAN_S), FFL.bearing(_p(x), _p(u))
    dev = FFL.off(mv[1], b) if mv is not None and b is not None else None
    return None if dev is None else (mv[0] * math.cos(math.radians(dev)), dev)


def _group(hid, eid, rear):
    return dict({"name": "Relief SU1 %s" % hid, "units": [hid], "task": "attack", "target": eid, "run": True,
                 "on_target_lost": "nearest"}, **({"attack_from": "rear"} if rear else {}))


class Support:
    """tac.su1: job locks (jobs, gen), flanker memory, score history and the per-tick cache for late_cost."""

    def __init__(self):
        self.tick, self.jobs, self.gen, self.seen, self.sh, self.served, self.rest = None, {}, None, {}, {}, set(), -INF
        self.tleft, self.late, self.h4try, self.h4prev, self.said, self.free, self.broken = {}, {}, {}, {}, {}, [], False

    def _wrap(self, tac, u, near, own):   # wider, stronger contact enemy beyond an uncovered side
        wa, cm = F2._width(u), _T(tac).CONTACT
        for e in sorted(near, key=lambda x: -x["men"]) if u.get("bearing") is not None else ():
            we, lat = F2._width(e), _rel(u, e)[1]
            for s in (1, -1) if e["men"] >= SU1_WRAP_MEN * u["men"] else ():   # overhang per side, offset included
                nb = [r for r in (_rel(u, b) + (F2._width(b),) for b in own if b["id"] != u["id"])
                      if s * r[1] > 0 and abs(r[1]) - r[2] / 2.0 <= wa / 2.0 + SU1_NEIGH_M and abs(r[0]) <= cm]
                if we / 2.0 + s * lat - wa / 2.0 >= SU1_WRAP_OVER * wa and not nb:
                    return e
        return None

    def _flankers(self, tac, u, near, foes, now, touch=None, own=()):   # [(t_hit, enemy)], seen 2 ticks in a row
        out, ids, touch = [], {e["id"] for e in near}, touch or {}
        for x in foes:
            key, d, rng = (u["id"], x["id"]), _d(u, x), _shot(tac, x)
            ok = (x["id"] not in ids and not x.get("routing") and d <= FFL.radius(tac, x, R2._role(tac, x))
                  and (not rng or d <= rng + SU1_MISSILE_M) and not touch.get(x["id"]))   # a free enemy
            cl = _closing(tac, x, u) if ok else None
            if not (cl and cl[0] >= SU1_CLOSE_MS and cl[1] <= SU1_HEAD_DEG and not any(   # it meets no other own
                    _d(b, x) < d and (_closing(tac, x, b) or (0, INF))[1] <= SU1_HEAD_DEG for b in own if b is not u)
                    and FFL.off(u.get("bearing"), FFL.bearing(_p(u), _p(x))) > SU1_FRONT_DEG):
                self.seen.pop(key, None)
                continue
            f = self.seen.get(key)
            f = self.seen[key] = (now, now) if f is None or now - f[1] > SPD.window(tac, 1) else (f[0], now)   # SPD1
            if now - f[0] + 1 >= SU1_SEEN_N:
                out.append((max(0.0, d - SU1_HIT_M) / cl[0], x))
        return sorted(out, key=lambda t: t[0])

    def _t_left(self, tac, u, sides, wrap, fire, env, fl, now):
        uid = u["id"]
        start = tac.init_men.get(uid, u["men"]) or u["men"] or 1
        brk = start * min(0.8, 0.5 + 0.1 * sides + 0.1 * wrap + 0.05 * fire)
        t = max(0.0, u["men"] - brk) / max(tac.losses(uid, now, SU1_LOSS_S) / float(SU1_LOSS_S), SU1_LOSS_MIN)
        sc = _h1(tac, "score", uid)
        if sc is not None:
            h = self.sh[uid] = [r for r in self.sh.get(uid, []) if 0 < now - r[0] <= SU1_LOSS_S] + [(now, sc)]
            rate = (sc - h[0][1]) / float(now - h[0][0]) if now > h[0][0] else 0.0
            t = min(t, max(0.0, SU1_BREAK_S - sc) / max(rate, SU1_DS_MIN))
        return min(t, SU1_ENV_T if env >= 2 else (fl[0][0] + SU1_ENV_T) if fl else INF), t

    def _spots(self, tac, st, foes, own, touch, now):
        mean = sum(F2._power(tac, x) for x in own) / float(max(1, len(own)))
        out = []
        for u in own:
            near = touch.get(u["id"])
            if not near or tac.is_general(u) or u["id"] in tac.retreating:
                continue
            secs = set()
            for e in near:     # a side or rear enemy counts only when it is on u (not on a line neighbour)
                o = FFL.bearing(_p(u), _p(e))
                o = 0.0 if u.get("bearing") is None or o is None else (o - u["bearing"] + 180.0) % 360.0 - 180.0
                sec = "front" if abs(o) < SU1_FRONT_DEG else "rear" if abs(o) > SU1_REAR_DEG else "lr"[o > 0]
                secs |= {sec} if sec == "front" or all(_d(b, e) >= _d(u, e) for b in own if b["id"] != u["id"]) else set()
            sides, rear, wrap = max(0, len(secs) - 1), int("rear" in secs), self._wrap(tac, u, near, own)
            fire = bool(u.get("under_fire")) or any(
                not touch.get(e["id"]) and 0 < _shot(tac, e) and _d(u, e) <= _shot(tac, e) + SU1_FIRE_M for e in foes)
            env = sides + (wrap is not None) + fire + 2 * rear
            fl = self._flankers(tac, u, near, foes, now, touch, own)
            tl, tb = self._t_left(tac, u, sides, wrap is not None, fire, env, fl, now)
            self.tleft[u["id"]] = tl
            if not ((fl and fl[0][0] <= SU1_TLEFT_CAP) or ((wrap is not None or sides or rear) and tb <= SU1_TLEFT_CAP)):
                continue          # fire alone or a plain frontal fight is H4's job
            self.served.add(u["id"])
            ids = {e["id"] for e in near}
            stake = F2._power(tac, u) / max(mean, 1e-6) * (SU1_CAVFOOT_K if _cav(tac, u) and any(
                not _cav(tac, e) for e in near) else 1.0) * (SU1_SHARE_K if any(
                    o["id"] != u["id"] and ids & {e["id"] for e in touch.get(o["id"]) or ()} for o in own) else 1.0)
            foe = fl[0][1] if fl else wrap if wrap is not None else max(near, key=lambda x: x["men"])
            out.append({"u": u, "env": env, "fl": fl, "wrap": wrap, "t_left": tl, "foe": foe,
                        "U": stake * (1 + env + len(fl)) / max(tl, SU1_T_MIN), "kind": "flank" if fl else "relief"})
        return sorted(out, key=lambda s: -s["U"])

    def route(self, v, e):   # (length, lane blocked): straight or a dogleg round a free enemy
        a, b = _p(v), _p(e)
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        blk = [f for f in self.free if f["id"] != e["id"] and FE._seg_d(_p(f), a, b) <= SU1_LANE_M]
        if not blk or L < 1e-6:
            return L, False
        f = min(blk, key=lambda x: math.hypot(x["x"] - a[0], x["z"] - a[1]))
        n = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
        s = -1.0 if (f["x"] - a[0]) * n[0] + (f["z"] - a[1]) * n[1] > 0 else 1.0
        w = (f["x"] + s * n[0] * SU1_DOGLEG_M, f["z"] + s * n[1] * SU1_DOGLEG_M)
        return math.hypot(w[0] - a[0], w[1] - a[1]) + math.hypot(b[0] - w[0], b[1] - w[1]), True

    def _eta(self, tac, v, e):
        return self.route(v, e)[0] / (NR.speed(tac, v) * SU1_RUN_K) if NR.speed(tac, v) else None

    def _pool(self, tac, st, foes, own, used, touch, now):
        mem = R2._mem(tac)
        skip = (set(used) | R2._busy(tac, mem) | set(self.jobs) | set(tac.retreating) | set(tac.directives or {}) | PTX.su1_skip(tac, st)
                | set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "hands_off", ()) or ()))
        skip |= set((tac.__dict__.get("_h2") or {}).get("job") or ()) | set(
            (tac.__dict__.get("_h2b") or {}).get("beside") or ())   # H2 side and H2b slot jobs
        res_ok = R2._reserve_ok(tac, st, foes, mem, used, now)
        front = lambda v: any(_d(v, e) <= SU1_FRONT_FREE_M and FFL.off(v.get("bearing"), FFL.bearing(_p(v), _p(e)))
                              < SU1_FRONT_DEG for e in foes)   # noqa: E731 (an enemy within 60 m in front)
        return [v for v in own if not (
            v["id"] in skip or tac.is_general(v) or R2._role(tac, v) not in HELPER_ROLES or touch.get(v["id"])
            or (tac.roles.get(v["id"]) == "line1" or front(v)) and not PTX.holds_off(tac, st, v["id"])   # fix 18.11.
            or R2._engaged(tac, v, foes) or R2._resting(tac, mem, v["id"], now) or R2._fat(tac, v["id"]) > SU1_FAT_MAX
            or v["men"] < SU1_MEN_MIN * (tac.init_men.get(v["id"], v["men"]) or 1)
            or (_h1(tac, "level", v["id"]) or 0) > SU1_LEVEL_MAX or (not res_ok and tac.roles.get(v["id"]) == "reserve")
            or FL.no_round(tac, v) or CMDH.refuse(tac, st, v, "SU1"))]   # FL1b: no pikes; CMD5a: the loan book

    def _h4_keep(self, tac, st, foes, used, touch, now):   # H4's in-time pick stays out of the pool
        mem, keep = R2._mem(tac), set()
        for u in tac.own(st):
            near = touch.get(u["id"])
            if (not near or u["id"] in mem["jobs"] or not R2.is_foot(tac, u) or not NR.fighting(tac, u, now, near)
                    or not R2.losing(tac, u, near, now)[0]):
                continue
            cur = (tac.assign.get(u["id"]) or (None,))[0]
            e = next((x for x in near if x["id"] == cur), None) or max(near, key=lambda x: x["men"])
            pick = R2.choose_foot(tac, st, foes, mem, used, u, e, now)
            if pick and (self._eta(tac, pick[1], e) or INF) <= self.tleft.get(u["id"], INF) - SU1_RELIEF_SLACK:
                keep.add(pick[1]["id"])
        return keep

    def _cost(self, tac, st, v, e, eta, kind, own):
        try:
            m = _T(tac).matchup(tac.db, v, R2._role(tac, v), e, R2._role(tac, e))
        except Exception:  # noqa
            m = 0.0
        c = eta + SU1_FAT_S * R2._fat(tac, v["id"]) - m - (SU1_RESERVE_S if tac.roles.get(v["id"]) == "reserve" else 0)
        c -= SU1_CAV_PREF_S if kind == "flank" and _cav(tac, v) else 0.0
        gens = [g for g in own if tac.is_general(g)]
        if v["id"] == (getattr(tac, "sp", None) or {}).get("escort") and gens and any(
                tac.is_free_cav(f, own, True) and _d(f, gens[0]) <= SU1_ESCORT_CAV_M for f in tac.foes(st)):
            c += SU1_ESCORT_S
        return c

    def _adopt(self, tac, st, used, now):   # an H4 reliever whose loser routed keeps its foe
        by, jobs = st["by_id"], (getattr(tac, "_h4", None) or {}).get("jobs") or {}
        cand = dict(self.h4prev, **jobs)
        self.h4prev = {k: dict(j) for k, j in jobs.items()}
        for loser, j in cand.items():
            rid, v, e = j.get("rel"), by.get(j.get("rel")), by.get(j.get("foe"))
            if (_alive(by.get(loser)) or rid in self.jobs or rid in used or not _alive(v) or not _alive(e)
                    or e.get("visible") is False):
                continue
            self.jobs[rid] = {"spot": loser, "foe": e["id"], "kind": "adopt", "t0": now, "seen": now,
                              "rear": bool(j.get("cav"))}
            tac.log("SU1: %s keeps fighting %s (its H4 relief of %s ended, %s routed)" % (rid, e["id"], loser, loser))

    def _end_why(self, tac, st, fid, used, j, hid, now):
        v, e, a = (st["by_id"].get(k) for k in (hid, j["foe"], j["spot"]))
        out = set(tac.retreating) | set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "hands_off", ()) or ())
        for bad, why in ((lambda: not _alive(v) or hid in out, "the helper is gone"),
                         (lambda: hid in used or hid in (tac.directives or {}), "the helper has another order"),
                         (lambda: not _alive(e) or j["foe"] not in fid, "%s routs, dies or is out of sight" % j["foe"]),
                         (lambda: (_h1(tac, "level", hid) or 0) >= SU1_ABORT_LEVEL, "the helper wavers"),
                         (lambda: now - j["seen"] > SU1_IDLE_S, "%d s without contact" % SU1_IDLE_S),
                         (lambda: CA.rerouted(tac, hid, "SU1", j.get("t0")), "re-routed by CMD5"),   # CMD5b
                         (lambda: j["kind"] != "adopt" and not _alive(a) and _d(v, e) > SU1_KEEP_M,
                          "%s routed, %s is far from %s" % (j["spot"], hid, j["foe"]))):
            if bad():
                return why
        if _csp().SP2_FIELD_ON and not _csp().spear_ok(tac, st, v, e, (), "SU1")[0]:
            return "spear gate: the spears are free or threw a rider out"   # SP2 fix 15.12.
        if j["kind"] == "flank" and _alive(a):
            cl = _closing(tac, e, a)
            if _d(a, e) > SU1_CALM_R * FFL.radius(tac, e, R2._role(tac, e)) and (cl is None or cl[0] < SU1_CLOSE_MS):
                if now - j.setdefault("calm", now) >= SU1_CALM_S:
                    return "%s stopped closing in" % j["foe"]
            else:
                j.pop("calm", None)
        return None

    def _run_jobs(self, tac, st, foes, used, touch, now, out):
        fid = {e["id"] for e in foes}
        for hid, j in list(self.jobs.items()):
            j["seen"] = now if touch.get(hid) else j["seen"]
            why = self._end_why(tac, st, fid, used, j, hid, now)
            v0, e0 = st["by_id"].get(hid), st["by_id"].get(j["foe"])
            if not why and v0 is not None and e0 is not None and _cav(tac, v0) and CMDH.gatec(tac, st, v0, e0):
                why = "SN5a gate C blocks the attack"   # CMD5 fix 17.12.: no job the gate turns into a lurk every tick
            if why:
                self.jobs.pop(hid, None)
                tac.log("SU1: %s ends its job on %s for %s (%s)" % (hid, j["foe"], j["spot"], why))
                continue
            out.append(_group(hid, j["foe"], j.get("rear")))
            used.add(hid)
            tac.notes[hid] = "SU1: helps %s against %s" % (j["spot"], j["foe"])

    def groups(self, tac, st, foes, used):
        now = st["tick"]
        self.tick, self.tleft, self.late, self.h4try, self.served = now, {}, {}, {}, set()
        if tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False) or not foes:
            return []
        own, out = tac.own(st), []
        touch = {u["id"]: NR.touching(u, foes) for u in own}
        touch.update({e["id"]: NR.touching(e, own) for e in foes})
        self.free = [e for e in foes if not touch.get(e["id"])]
        self._adopt(tac, st, used, now)
        self._run_jobs(tac, st, foes, used, touch, now, out)
        spots = self._spots(tac, st, foes, own, touch, now)
        spots = CA.order(tac, st, spots, "SU1")   # CMD5b: requests by stake and urgency
        keep = self._h4_keep(tac, st, foes, used, touch, now)
        pool = [v for v in self._pool(tac, st, foes, own, used, touch, now) if v["id"] not in keep]
        rs = getattr(tac, "rs_job", None) or {}
        for s in spots:
            u, e, fl = s["u"], s["foe"], s["fl"]
            if any(j["spot"] == u["id"] for j in self.jobs.values()):
                continue
            win, best = (fl[0][0] + SU1_FLANK_SLACK) if fl else s["t_left"] - SU1_RELIEF_SLACK, None
            for v in pool:
                eta = None if v["id"] in rs and rs[v["id"]][0] != e["id"] else self._eta(tac, v, e)
                mates = [m for m in own if m["id"] != v["id"] and _d(m, e) <= SU1_MATE_M]
                if _csp().SP2_FIELD_ON and not _csp().spear_ok(tac, st, v, e, [m["id"] for m in mates], "SU1")[0]:
                    continue   # SP2 fix 15.12.: no rider relief on free spears or on spears that threw a rider out
                if _cav(tac, v) and CMDH.gatec(tac, st, v, e):
                    continue   # CMD5 fix 17.12.: SN5a gate C blocks this attack (village, siege): another helper
                if (eta is None or eta > win   # GP2: flank by unit count against the one enemy (1.0 off)
                        or sum(GP.ratio(tac, x, e) for x in [v] + mates) * GP.flank_u(tac, [v] + mates, [e]) < SU1_GANG_MIN):
                    continue
                c = self._cost(tac, st, v, e, eta, s["kind"], own) + PTX.spare_cost(tac, st, v["id"])   # PT1 owner 18.11.
                c += CA.lend_cost(tac, st, v, u, "SU1", c)   # CMD5b: the commander's cost (swap, deny INF, pull)
                if c >= CA.INF:
                    continue
                best = (c, v, eta) if best is None or c < best[0] else best
            if best is None:
                self.late[u["id"]] = s
                if now - self.said.get(u["id"], -INF) > SU1_SAY_GAP_S:   # once until it was not late for 10 s
                    tac.log("SU1: no helper in time for %s (%.0f s left): general covers" % (u["id"], s["t_left"]))
                self.said[u["id"]] = now
                continue
            v, rear = best[1], s["kind"] == "relief" and _cav(tac, best[1])
            pool.remove(v)
            self.jobs[v["id"]] = {"spot": u["id"], "foe": e["id"], "kind": s["kind"], "t0": now, "seen": now,
                                  "rear": rear}
            out.append(_group(v["id"], e["id"], rear))
            used.add(v["id"])
            tac.notes[v["id"]] = "SU1: helps %s against %s" % (u["id"], e["id"])
            tac.log("SU1: %s %s: %s %s (eta %.0f s)" % (u["id"], "flanked by %s (hits in %.0f s)" % (e["id"], fl[0][0])
                    if fl else "%s by %s (env %d, %.0f s left)" % ("wrapped" if s["wrap"] is not None else "pressed",
                    e["id"], s["env"], s["t_left"]), v["id"], "intercepts" if fl else "relieves", best[2]))
        return out

    def late_cost(self, tac, v, u, e, eta):   # H4 (choose_foot): +100 for a late reliever, +100 for a blocked lane
        try:
            if not getattr(_T(tac), "SU1_ON", False) or self.tick != getattr(tac, "tick", None):
                return 0.0
            extra = SU1_LATE_COST * ((eta > self.tleft.get(u["id"], INF) - SU1_RELIEF_SLACK) + self.route(v, e)[1])
            self.h4try[u["id"]] = min(self.h4try.get(u["id"], INF), extra)
            return extra
        except Exception:  # noqa
            return 0.0

    def _reach(self, tac, g, x):   # the general reaches x within SU1_GEN_REACH_S
        return (self._eta(tac, g, x) or INF) <= SU1_GEN_REACH_S

    def _gang(self, tac, g, own, x, hl=()):   # GP2: the general and own units within SU1_MATE_M of x against x (+ hl)
        ms = [m for m in own if m is g or _d(m, x) <= SU1_MATE_M]
        return sum(GP.strength(tac, m, x, hl) for m in ms) * GP.flank_u(tac, ms, [x] + list(hl))

    def _gen_pick(self, tac, st, g, own, touch, now):
        reach = lambda x: self._reach(tac, g, x)   # noqa: E731
        last, cands, out = getattr(tac, "last_groups", None) or [], [], (tac.__dict__.get("_f5") or {}).get("out") or {}
        for c in own:
            near = touch.get(c["id"]) or []
            if c["id"] == g["id"] or not _cav(tac, c) or not near or c["id"] in out:   # F5 ride-out: not flanked
                continue
            tgt = next((x.get("target") for x in last if c["id"] in (x.get("units") or ())), None)
            cands += [(x, c) for x in near if x["id"] != tgt and (len(near) >= 2 or tgt is not None)   # a flanker:
                      and FFL.off(c.get("bearing"), FFL.bearing(_p(c), _p(x))) > SU1_FRONT_DEG]   # not its target, side
        gang = lambda x, hl=(): self._gang(tac, g, own, x, hl)   # noqa: E731 (GP2: flank by unit count, 1.0 off)
        cands = [(x, c) for x, c in cands if R2._role(tac, x) != "elephant" and reach(x) and gang(x) >= SU1_GEN_GANG]
        if cands:
            x, c = min(cands, key=lambda t: (SPG.spear_db(tac, t[0]), -GP.ratio(tac, g, t[0])))
            return x, c, "%s flanked" % c["id"]
        late = dict(self.late) if self.tick == now else {}
        for loser, j in (((getattr(tac, "_h4", None) or {}).get("jobs") or {}) if self.tick == now else {}).items():
            if (j.get("t0") == now and self.h4try.get(loser, 0) >= SU1_LATE_COST and loser not in late
                    and loser in self.served and j["foe"] in st["by_id"]):   # only spots that pass the gate
                late[loser] = {"u": st["by_id"][loser], "foe": st["by_id"][j["foe"]], "U": 0.0,
                               "t_left": self.tleft.get(loser, 0.0)}
        for s in sorted(late.values(), key=lambda s: -s["U"]):   # he too must come before the unit breaks; into a
            x = s["foe"]                                          # melee cluster: gang vs the enemies beside x too
            if (_alive(x) and R2._role(tac, x) != "elephant" and reach(x) and not RG.owns(tac, s)   # SU1g: rider fights
                    and (self._eta(tac, g, x) or INF) <= s.get("t_left", 0) + SU1_GEN_SLACK_S
                    and gang(x, [f for f in tac.foes(st) if f is not x and _d(f, x) <= SU1_MATE_M]) >= SU1_GEN_GANG):
                return s["foe"], s["u"], "covers %s, no helper in time" % s["u"]["id"]
        return None

    def _even_pick(self, tac, st, g, own, touch, now):
        """SU1 fix 15.12.: (enemy, own unit it binds, reason) for the bound enemy foot unit whose own opponents lose in an
        even line fight, or None (see SU1_EVEN_ON). Never raises (None)."""
        try:
            PO, GR3 = (sys.modules.get(n) or __import__(n) for n in ("twai_posture", "twai_genrear"))
            r = PO.ratio(tac, st)
            if r is None or not PO.DEFEND_AT <= r <= PO.ATTACK_AT:
                return None
            foot = lambda u: R2._role(tac, u) in SU1_EVEN_FOOT   # noqa: E731
            bound = {}   # enemy id -> (enemy, [own foot units on it])
            for c in own:
                for x in touch.get(c["id"]) or ():
                    if c["id"] != g["id"] and _alive(c) and foot(c) and _alive(x) and foot(x):
                        bound.setdefault(x["id"], (x, []))[1].append(c)
            if len({c["id"] for _x, cs in bound.values() for c in cs}) < SU1_EVEN_LINE_N:
                return None
            foes, cands = tac.foes(st), []
            for x, cs in bound.values():
                if not any(FFL.off(x.get("bearing"), FFL.bearing(_p(x), _p(c))) <= SU1_FRONT_DEG for c in cs):
                    continue   # not a frontal fight (an own unit already on his side or rear): no even strike
                fv = sum(GP.strength(tac, c, x, [f for f in touch[c["id"]] if f is not x]) for c in cs) * GP.flank_u(tac, cs, [x])
                hl = [f for f in foes if f is not x and _d(f, x) <= SU1_MATE_M]
                if fv < SU1_EVEN_LOSE_R and self._reach(tac, g, x) and self._gang(tac, g, own, x, hl) >= SU1_GEN_GANG:
                    cands.append((fv, SPG.spear_db(tac, x), x, min(cs, key=lambda c: GP.ratio(tac, c, x))))
            if not cands or GR3._gen_why(tac, st, g, foes, own, now) is not None:   # GEN3's gates for the general
                return None
            home = (sys.modules.get("twai_genradius") or __import__("twai_genradius")).home(tac, st, g)
            for fv, _sp, x, c in sorted(cands, key=lambda t: t[:2])[:SU1_EVEN_TRY_N]:
                if (isinstance(GR3._cand_why(tac, st, g, x, foes, own, now, home), str) or not SL.GS1_ON
                        or (GS.H5_WAY_ON and GS.way_side(tac, g, x, foes, own, True)[0] is None)
                        or not GR3.timing(tac, st, g, x, foes, own, GR3.GEN3_STRIKE_S)[0]):
                    continue
                return x, c, "even fight, army ratio %.2f: %s loses to %s (%.2f)" % (r, c["id"], x["id"], fv)
            if SU1_REINFORCE_ON:   # SU1 reinforce: no safe flank or rear strike: he joins the losing own unit from behind it
                return RF.pick(tac, st, g, foes, own, cands, now)
        except Exception:  # noqa: BLE001
            pass
        return None

    def general(self, tac, st, g, foes):
        now = st["tick"]
        if tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False) or not GS.mounted(tac, g):
            return None
        own, j = tac.own(st), self.gen
        touch = {u["id"]: NR.touching(u, foes) for u in own}
        mine, share = touch.get(g["id"]) or [], GS.men_share(tac, g)
        if j:
            e, c = st["by_id"].get(j["foe"]), st["by_id"].get(j["for"])
            lw = RG.leave(tac, st, g, j, foes, now)   # SU1g: his losses, his men share, the forecast
            lw = "SU1g: %s" % lw if lw else RF.leave(tac, st, g, j, foes, own, touch, now)   # SU1 reinforce: its own leaves
            for bad, why in ((lambda: not _alive(e) or e.get("visible") is False, "%s routs or dies" % j["foe"]),
                             (lambda: now - j["t0"] >= SU1_GEN_FREE_S and (not _alive(c) or not touch.get(c["id"])),
                              "%s is free or gone" % j["for"]),
                             (lambda: share < SU1_GEN_END_MEN or (_h1(tac, "level", g["id"]) or 0) >= SU1_ABORT_LEVEL,
                              "the general is worn"),
                             (lambda: lw, lw),
                             (lambda: now - j["t0"] > SU1_GEN_S, "%d s over" % SU1_GEN_S),
                             (lambda: not j.get("su1g") and _gn2_end(tac, st, g, foes), "GN2 radius"),
                             (lambda: GNP.reach_lost(tac, g, e, j, now) if GNP.GN1_ON else now - j["t0"] >= SU1_GEN_FREE_S
                              and _d(g, e) > SU1_GEN_GAIN * j["d0"], GNP.REACH_TXT[GNP.GN1_ON] % j["foe"])):
                if bad():
                    self.gen, self.rest = None, now
                    tac.log("SU1: general %s ends his strike on %s (%s)" % (g["id"], j["foe"], why))
                    return None
        else:
            held = (share < SU1_GEN_MEN or GS.striking(tac) or CPP.su1_blocked(tac, now)   # CPP1: GEN3 too
                    or now - self.rest < SU1_GEN_REST_S)
            got = None if held else self._gen_pick(tac, st, g, own, touch, now)
            sg = None if got else RG.pick(tac, st, g, foes, self, now)   # SU1g: a losing own rider, GEN3 no block
            got = got or sg
            if got is None and not held and SU1_EVEN_ON:   # SU1 fix 15.12.: last, an even line fight (SU1g keeps its turn)
                got = self._even_pick(tac, st, g, own, touch, now)
            rf = RF.is_rf(got)   # SU1 reinforce: the CMD4c danger guard of RF.pick replaces PT1's escape forecast (a line fight)
            if got is None or any(x["id"] != got[0]["id"] for x in mine) or not (rf or PTX.gen_ok(tac, st, g, got[0], foes)):
                return None
            if not sg and not _gn2_ok(tac, st, g, got, foes):   # SU1g: its reach in time replaces the radius
                return None
            # SU1 reinforce: no GS1 side and no strike timing for a reinforce (RF.pick checked way and danger)
            if SL.GS1_ON and not rf and not SL.ok(tac, g, got[0], own):   # GS1: a free side, the target not surrounded
                return None
            if not sg and not rf and SU1_GATE_ON and not su1_gate(tac, st, g, got[0], foes, own, now):   # SU1 fix 14.12.
                return None
            self.gen = j ={"foe": got[0]["id"], "for": got[1]["id"], "t0": now, "d0": _d(g, got[0]), "rf": rf}
            if sg:
                RG.started(tac, st, g, j, now)   # SU1g: marks the job, ends a running GEN3 strike
            tac.log("SU1: general %s %s (SU1 fix 15.12.)" % (g["id"], got[2]) if rf else
                    "SU1: general strikes %s in the rear (%s)" % (got[0]["id"], got[2]))
        if j.get("rf"):   # SU1 reinforce: the reinforce group (move behind the unit, then attack); none ends the job
            grp = RF.group(tac, st, g, j, own, foes)
            if grp is None:
                self.gen, self.rest = None, now
            return grp
        tac.notes[g["id"]] = "General: SU1 rear strike on %s (for %s)" % (j["foe"], j["for"])
        grp = {"name": "General SU1 rear strike", "units": [g["id"]], "task": "attack", "target": j["foe"],
               "attack_from": "rear", "run": True, "on_target_lost": "halt", "cycle": False}
        if SL.GS1_ON:   # GS1: re-checked every tick; no free side ends the strike
            grp = SL.shape(tac, st, g, st["by_id"].get(j["foe"]), own, grp)
            if grp is None:
                self.gen, self.rest = None, now
        return grp


def su1_gate(tac, st, g, x, foes, own, now):
    """SU1 fix 14.12.: True when a new SU1 general strike on x may start: GEN3's rider timing (twai_genrear.timing:
    ride in, GEN3_STRIKE_S of strike, the run back, against every free enemy rider) must hold. The first GS1 side
    whose way is clear of enemy foot (H5's twai_genstrike.way_side) is handed to GS1 (prefer_side); none clear:
    GS1's shortest free side as before. Logged at most once per target and reason in SU1_SAY_GAP_S. Never raises
    (an error lets the strike start as before)."""
    try:
        GR3 = sys.modules.get("twai_genrear") or __import__("twai_genrear")
        why, side = None, None
        ok, e, eta, need = GR3.timing(tac, st, g, x, foes, own, GR3.GEN3_STRIKE_S)
        if not ok:
            why = ("GEN3 timing: %s free %.0f s away, way back %.0f s" % (e["id"], eta or 0.0, need or 0.0)
                   if e is not None else "GEN3 timing: speed unknown")
        elif GS.H5_WAY_ON:
            side, _b = GS.way_side(tac, g, x, foes, own)
        if why:
            said = tac.__dict__.setdefault("_su1gate", {})
            key = (g["id"], x["id"], why[:12])
            if now - said.get(key, -INF) >= SU1_SAY_GAP_S:
                said[key] = now
                tac.log("SU1: general %s no strike on %s (%s) (SU1 fix 14.12.)" % (g["id"], x["id"], why))
            return False
        if side and SL.GS1_ON:
            SL.prefer_side(tac, g["id"], x["id"], side)   # GS1 rides the side whose way was checked
        return True
    except Exception:  # noqa: BLE001
        return True


def _gn2_ok(tac, st, g, got, foes):   # GN2 (owner 21.11.): radius round his place; any error: old rule
    try:
        import twai_genradius as GR
        what = "SU1 cover for %s" % got[1]["id"] if "covers" in got[2] or "flanked" in got[2] else "SU1 strike"
        return GR.start_ok(tac, st, g, (got[0]["x"], got[0]["z"]), foes, what, got[0]["id"])
    except Exception:  # noqa
        return True


def _gn2_end(tac, st, g, foes):
    try:
        import twai_genradius as GR
        return GR.end_why(tac, st, g, foes, "SU1")
    except Exception:  # noqa
        return None


def _safe(tac, s, call, empty):
    try:
        return call()
    except Exception as ex:  # a running battle must not stop because of one rule
        if not s.broken:
            s.broken = True
            tac.log("SU1: error (%s: %s), no support this tick" % (type(ex).__name__, ex))
        return empty


def groups(tac, st, foes, used):   # hook in Tactician.step before H4: helper groups, their units join used
    s, mark = tac.__dict__.get("su1") or tac.__dict__.setdefault("su1", Support()), set(used)
    out = _safe(tac, s, lambda: s.groups(tac, st, foes, used), None)
    if out is None:
        used.intersection_update(mark)
    return out or []


def general_group(tac, st, g, foes):   # hook in Tactician.general_groups after withdraw and endgame
    s = tac.__dict__.get("su1")
    return _safe(tac, s, lambda: s.general(tac, st, g, foes), None) if s is not None else None
