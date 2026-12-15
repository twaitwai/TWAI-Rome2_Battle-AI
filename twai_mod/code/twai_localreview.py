"""twai_localreview.py - LV2 (owner list 24.11.): local reviews for level easy, in Claude's answer format.

Why: at levels normal and hard Claude is asked during the battle (Commander.tick: tac.want_claude, tac.asked, the
answer goes to tac.set_plan). In the won battle 20261124_190959 (hard) his reviews 2 to 6 pulled the javelin riders
out of a lost duel, put free units onto the extra attackers of an outnumbered unit from the flank, bound his shock
riders with javelins, sent riders into the rear of his bound general and, once won, stopped the chase of his fleeing
general for the rear of his last bound foot. Level easy never asks Claude (owner rule common.7: every rule works
without Claude), so this module answers the same questions locally, after the LV1 local start plan (twai_localplan).

Parts:
  situation(tac, st) -> LV1's situation (twai_localplan.situation) plus the live keys below (keys added only).
  review(sit, why)   -> answer dict in Claude's answer format {"intent", "keep_plan": True, "directives": [...]}.
                        Pure function of the situation and the why reasons, no tactician (LV3b compares it with
                        Claude's answers through twai_dev/tools/lv3_adapter.py).
  step(cmdr, st)     -> the live part, called by twai_localplan.step on every tick after the local start plan: the
                        C0r triggers at easy, tac.want_claude, tac.asked, situation, review, a GN1 forecast check for
                        rider fights against riders and GN2 for the general, tac.set_plan (only when the answer has
                        directives), PTC.answered, log, plans log record.
LR1b (game test 06.12.: A1.4 rear charge on E1.2 with both ways round blocked, then 93 s on a 60 s directive):
switch LR1B_ON. situation() adds "lr1b_no_way" [[own, enemy, [blocker ids]]] from FR1's own way check
(twai_flankround.ways_blocked); side_for gives no side for such a pair, so the rules pick the next reachable unit or
target. step() ends LR1's own directives at their time (tactics would extend an attack up to 90 s).
Switch LR1_ON. Only level easy and only plain field battles (twai_localplan.plain_field and its level gate). Never
raises ("LR1 error: ..." in the log; after LR1_ERR_MAX errors the reviews stop for the battle). No twai_tactics import
at module level; the free angle check (LV4) imports twai_gangup (F3_MIN_DEG) and with it twai_tactics on first use.

Situation keys added to LV1's schema (all optional for review; the corpus adapter fills what the briefing gives):
  tick, phase        game tick, tactician phase
  battle_state       {"label": ready | even | ahead | critical | won | lost ..., "balance": [own, his]} (H6 verdict)
  opposite, escort   {own id: enemy id} and the escort id of the current plan (twai_startplan state)
  abilities          {ability name: ready (bool)} for the names the general has (twai_genabil), None when unknown
  routing            {"own": [{"id", "pos", "men"}], "his": [...]}: routing units (not in own/his)
  per unit           melee_with [ids of the other side within 25 m, as the briefing], state {"word", "break",
                     "morale"} (H1), motion {"moving", "speed", "brg"}, role, directive {"action", "target",
                     "left_s", "age_s"}, idle (s), mounted (bool)

Rules of review (one job per unit, in this order; owner rule ids in brackets):
  1 escape   "Plan task broken: X (... failed: ...)": a rider or missile unit out of melee moves to a safe spot
             beside and behind its own side, away from every enemy (missile.5 MD1; cavalry.18: nobody in melee turns).
  2 general  his general bound in melee by our general or foot: the nearest free melee rider hits his rear
             (cavalry.7 F3; javelin riders with ammunition never charge).
  3 won      battle state won: free melee riders and our general go into the rear of his last bound foot, the chase
             of a fleeing unit (his general included) ends (cavalry.4: spears only bound or from the rear). LV4: only
             into a side the own units already on it leave free (rear first, else the near flank; common.11).
  4 bind     his free shock riders near the fight: a free javelin rider with ammunition binds each by shooting
             (keep range, twai_tactics directive_groups) when the matchup is not never or loses (cavalry.14).
  5 helpers  an outnumbered own unit (why "Outnumbered" or two enemies in melee): the nearest free own unit onto its
             extra attacker first, then onto its pair, foot before riders, idle units first (common.9, foot.14, H2);
             LV4 (common.11): then more helpers on the same attackers while free sides are left. The front is the
             binder's; each helper takes its own free side (its near flank or the rear, F3 two angles: F3_MIN_DEG
             from every own unit in melee with the enemy and every attacker of this answer); no blob.
  6 finish   a wavering or shaken enemy (H1 word wavering, break 40+) gets the nearest free unit (B2b, cavalry.6).
  7 ability  the general orders rally (own unit routing or at break 70+ within reach, general.6) or inspire (a
             shaken own unit in melee within reach), only when the engine says it is ready.
  Riders attack a spear or pike unit only bound and from the rear (cavalry.4, cavalry.20). Foot attacks pikes and
  phalanx units (pike, hoplite, pike_inf) only bound and from the flank or rear (spears.5, spears.8, spears.17); the
  front of plain spears (spear_inf) is no bar for foot (LV4). Foot never targets riders (foot can catch) and never a
  target it cannot catch (MATCHUP catch n), except plain spear foot on a rider already bound in melee (spears.16).
  A unit whose plan task became unreachable gets no job: PT1 ended the task, it goes back to its role (common.12).
  Missile foot and javelin riders with ammunition never melee
  (missile.7, missile.11). A block member (pike or hoplite phalanx) is never a helper: BA1 would move the whole
  block straight ahead (spears.15, LV3b). The escort of the general is no helper while one of his free shock riders is not bound
  (PT1 escort; owner: never strip the last escort). keep_plan is always true: the engine re-pairs the line itself
  and a full plan from a review would reset the phase (set_plan: anchor moved > 60 m -> form).
"""
from twai_unitq import append_json_line   # P2b T17 M7
import json
import math
import re
import time

import twai_cavspear as CSP   # SP2 fix 15.12.: the one spear gate
import twai_whiteflag as WD   # WD3: LR1 evade moves never become a white flag

LR1_ON = True               # LV2 (owner wish: every new switch on)
LR1B_ON = True              # LR1b: no side attack where FR1 finds both ways round blocked; directives end at their time
LR1_ERR_MAX = 3             # errors in one battle before the local reviews stop
CONTACT_M = 35.0            # engine contact (twai_tactics CONTACT 25 m * 1.4, contacts() and the Outnumbered ask)
MELEE_M = 25.0              # melee in the briefing (twai_tactics CONTACT)
FLEE_SPEED = 3.0            # guessed: an enemy unit moving faster than this (m/s) away from the own army flees
FLEE_COS = 0.5              # guessed: ... within 60 deg of the line from the own centre to it
BIND_M = 200.0              # guessed: his free shock riders this close to an own unit in a fight get a javelin binder
HELP_M = 150.0              # free own units this close help (twai_tactics Outnumbered "free nearby": 150 m)
FINISH_M = 120.0            # guessed: a free own unit this close finishes a wavering or shaken enemy
THREAT_M = 150.0            # our general joins the won rear charge only with no free shock rider of his this close
GEN_JOIN_M = 100.0          # ... and only on a target this close to him (twai_genradius GN2_RADIUS_M, from his place)
SAFE_SIDE_M = 120.0         # guessed: out of a lost duel this far beside the own army centre on its own side ...
SAFE_BACK_M = 30.0          # ... and this far behind it (then 60 m steps back until every enemy is SAFE_FOE_M away)
SAFE_FOE_M = 150.0
CALM_S = 12                 # twai_tactics DIRECTIVE_CALM_S: a different directive for a unit within this is queued
REACH_M = 70.0              # reach of the general's abilities (about 70 m, twai_genabil)
SHAKEN_BREAK = 40           # H1 band "shaken" (twai_combatstate.BANDS)
RALLY_BREAK = 70            # general.6: rally only for an own unit at break 70+
FOOT_S, CAV_S, MOVE_S = 90, 60, 30   # directive seconds as Claude gave them in 20261124_190959
WHY = "local review"

FOOT_ARMS = ("spears_and_pikes", "melee_foot", "missile_foot")
RIDER_CLS = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
SHOCK_CLS = ("shock_cav", "melee_cav", "general", "chariot")     # his riders that charge (LV1 SHOCK)
SPEAR_CLS = ("pike phalanx", "spear phalanx", "spear_inf", "pike_inf")   # riders: never these fronts (cavalry.20)
HARD_CLS = ("pike phalanx", "spear phalanx", "pike_inf")   # LV4 (spears.17): foot never these fronts; plain spears ok
BAD_CAV = ("never", "loses", "loses clearly")   # EL6: 5 grades (old 3 word records too)
GOOD = ("wins clearly", "wins", "even")
SHAKEN_WORDS = ("shaken", "near break", "near", "about to rout")

OUT_RE = re.compile(r"^Outnumbered: ([AE]\d+\.\d+) fights ([^;]+?)(?:; free nearby: (.*))?$")
IDLE_RE = re.compile(r"^idle: ([AE]\d+\.\d+) has stood")
BROKEN_RE = re.compile(r"^Plan task broken: ([AE]\d+\.\d+) \((.*)\)$")
ID_RE = re.compile(r"[AE]\d+\.\d+")


# ---------------------------------------------------------------- 1. why reasons

def parse_why(why):
    """Events of the why list (twai_tactics.want_claude reasons)."""
    ev = {"out": [], "idle": [], "broken": [], "routing": [], "won": False, "critical": False, "lost": False,
          "change": [], "timed": False}
    for w in why or []:
        w = str(w)
        m = OUT_RE.match(w)
        if m:
            ev["out"].append((m.group(1), ID_RE.findall(m.group(2)), ID_RE.findall(m.group(3) or "")))
            continue
        m = IDLE_RE.match(w)
        if m:
            ev["idle"].append(m.group(1))
            continue
        m = BROKEN_RE.match(w)
        if m:
            foe = next((x for x in ID_RE.findall(m.group(2)) if x[0] != m.group(1)[0]), None)
            ev["broken"].append((m.group(1), m.group(2), foe))
            continue
        if w.startswith("Routing:"):
            ev["routing"] += ID_RE.findall(w)
        elif w.startswith("Battle state won"):
            ev["won"] = True
        elif w.startswith("Battle state critical"):
            ev["critical"] = True
        elif w.startswith(("Battle hopeless", "Battle state lost")):
            ev["lost"] = True
        elif w.startswith("Battle state change"):
            ev["change"].append(w)
        elif w.startswith("Review"):
            ev["timed"] = True
    return ev


# ---------------------------------------------------------------- 2. review: the answer from the situation

def _pos(u):
    p = u.get("pos") if u else None
    return (float(p[0]), float(p[1])) if p else None


def _dist(a, b):
    pa, pb = _pos(a), _pos(b)
    if pa is None or pb is None:
        return 1e9
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def _cent(units):
    ps = [_pos(u) for u in units if _pos(u)]
    if not ps:
        return None
    return (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))


def mounted(u):
    if u.get("mounted") is not None:
        return bool(u["mounted"])
    return u.get("class") in RIDER_CLS or u.get("arm") == "cavalry"


def javelin(u):
    """A javelin rider with ammunition (it shoots and keeps its distance; without ammunition it is a melee rider)."""
    return u.get("class") == "missile_cav" and (u.get("ammo") is None or float(u.get("ammo") or 0) > 0)


def melee_rider(u):
    return mounted(u) and not javelin(u) and not u.get("general")


def spearish(e):
    """Any spear or pike unit: riders never attack its front (cavalry.4, cavalry.20)."""
    return not mounted(e) and bool(e.get("pike") or e.get("block") or e.get("class") in SPEAR_CLS
                                   or e.get("arm") == "spears_and_pikes")


def hard_front(e):
    """Pikes and phalanx units (pike, hoplite, pike_inf): foot never attacks their front (spears.5, spears.17). The
    front of plain spears (spear_inf) is no bar for foot (owner 24.11., LV4)."""
    return not mounted(e) and bool(e.get("pike") or e.get("block") or e.get("class") in HARD_CLS)


def plain_spear(u):
    """Plain spear foot (spear_inf, no pike, no block): it may attack a rider already bound in melee (spears.16)."""
    return (not mounted(u) and not u.get("missile") and not u.get("block") and not u.get("pike")
            and u.get("class") not in HARD_CLS and (u.get("class") == "spear_inf" or u.get("arm") == "spears_and_pikes"))


def _f3():
    """F3's two angle rule (twai_gangup: F3_MIN_DEG, twai_tactics.angle_between); imports the tactician module."""
    import twai_gangup as GU
    return GU.F3_MIN_DEG, GU.T.angle_between


def _vec(e, u):
    pe, pu = _pos(e), _pos(u)
    if pe is None or pu is None:
        return None
    n = math.hypot(pu[0] - pe[0], pu[1] - pe[1])
    return ((pu[0] - pe[0]) / n, (pu[1] - pe[1]) / n) if n > 1e-6 else None


def _brk(u):
    try:
        return float((u.get("state") or {}).get("break") or 0)
    except (TypeError, ValueError):
        return 0.0


def shaken(u):
    s = u.get("state") or {}
    return s.get("word") in ("wavering", "broken") or s.get("morale") in SHAKEN_WORDS or _brk(u) >= SHAKEN_BREAK


class _Review:
    def __init__(self, sit, why):
        self.sit = sit
        self.own = {u["id"]: u for u in sit.get("own") or []}
        self.his = {e["id"]: e for e in sit.get("his") or []}
        self.table = (sit.get("matchup") or {}).get("table") or {}
        self.opp = dict(sit.get("opposite") or {})
        self.escort = sit.get("escort")
        self.phase = sit.get("phase")
        self.ev = parse_why(why)
        label = str((sit.get("battle_state") or {}).get("label") or "").lower()
        self.won = self.ev["won"] or label == "won"
        self.melee = set()
        for u in self.own.values():
            for x in u.get("melee_with") or []:
                if x in self.his:
                    self.melee.add((u["id"], x))
        for e in self.his.values():
            for x in e.get("melee_with") or []:
                if x in self.own:
                    self.melee.add((x, e["id"]))
        for a, es, _free in self.ev["out"]:
            for e in es:
                if a in self.own and e in self.his:
                    self.melee.add((a, e))
        self.c_own = _cent(self.own.values())
        self.used, self.dirs, self.parts, self.hits = set(), [], [], {}
        self.threats = []
        self.sides = {}     # LV4: enemy id -> directions (from it) given to attackers in this answer
        # LV4 (common.12): a unit whose plan task became unreachable goes back to its role (PT1 ended the task): no job
        self.back = {uid for uid, reason, _foe in self.ev["broken"] if "unreachable" in reason}
        import twai_sitprofile as SPF   # LV5: the whole battle on scales (None with LV5_ON off: rules as before)
        self.pf = SPF.profile(sit) if SPF.LV5_ON else None
        self.no_way = {(a, e): by for a, e, by in sit.get("lr1b_no_way") or ()}   # LR1b: FR1 both ways round blocked

    # -- facts
    def res(self, a, e):
        return ((self.table.get(a["id"]) or {}).get(e["id"]) or {}).get("result")

    def catch(self, a, e):
        return ((self.table.get(a["id"]) or {}).get(e["id"]) or {}).get("catch")

    def fighting(self, e):
        return sorted(a for a, x in self.melee if x == e["id"] and a in self.own)

    def in_melee(self, u):
        return any(a == u["id"] for a, _x in self.melee)

    def bound(self, e):
        return bool(self.fighting(e)) or any(_dist(u, e) < CONTACT_M for u in self.own.values())

    def fleeing(self, e):
        m = e.get("motion") or {}
        if not m.get("moving") or float(m.get("speed") or 0) < FLEE_SPEED or m.get("brg") is None:
            return False
        p, c = _pos(e), self.c_own
        if p is None or c is None:
            return False
        dx, dz = p[0] - c[0], p[1] - c[1]
        n = math.hypot(dx, dz)
        if n < 1:
            return False
        b = math.radians(float(m["brg"]))
        return (math.sin(b) * dx + math.cos(b) * dz) / n >= FLEE_COS

    def general(self):
        return next((u for u in self.own.values() if u.get("general")), None)

    def free(self, u, target=None, override=False):
        """Fit for a new job: not used in this answer, not in melee, not wavering, no running attack directive on
        another target (unless override), no directive younger than CALM_S on another job."""
        if u["id"] in self.used or u["id"] in self.back or self.in_melee(u):
            return False
        if (u.get("state") or {}).get("word") in ("wavering", "broken"):
            return False
        d = u.get("directive") or {}
        same = target is not None and d.get("target") == target["id"]
        if d and not same:
            if d.get("age_s") is not None and float(d["age_s"]) < CALM_S:
                return False
            if (d.get("action") in ("attack", None)) and float(d.get("left_s") or 0) > 0 and not override:
                return False
        return True

    # -- free angles (LV4, common.11): the front is the binder's; each further attacker takes its own free side
    def front(self, e):
        """Direction from e to its binder: the opposite pair when it fights e, else the first own unit in melee with
        it, else the nearest own unit in contact. None without positions or binder."""
        fs = self.fighting(e)
        if not fs:
            fs = [u["id"] for u in sorted(self.own.values(), key=lambda u: (_dist(u, e), u["id"]))
                  if _dist(u, e) < CONTACT_M][:1]
        pair = next((a for a, x in sorted(self.opp.items()) if x == e["id"] and a in fs), None)
        return _vec(e, self.own.get(pair or (fs[0] if fs else None)))

    def taken(self, e):
        """Directions (from e) already used: every own unit in melee with it and the attackers of this answer."""
        out = [_vec(e, self.own[a]) for a in self.fighting(e)]
        return [d for d in out if d] + list(self.sides.get(e["id"], []))

    def side_dir(self, e, u, how):
        """Direction (from e) of an attack from "rear", "flank" (the near flank of u, as F3 _dir) or None (natural)."""
        f = self.front(e)
        if f is None or how is None:
            return _vec(e, u)
        if how == "rear":
            return (-f[0], -f[1])
        p = (-f[1], f[0])
        v = _vec(e, u) or p
        return p if p[0] * v[0] + p[1] * v[1] >= 0 else (-p[0], -p[1])

    def open_sides(self, e):
        """Free sides of a bound enemy (left, right, rear: F3 two angles, at least F3_MIN_DEG from every taken
        direction). Without positions the old cap: one helper while fewer than two own units fight it."""
        f = self.front(e)
        if f is None:
            return ["any"] if len(self.fighting(e)) < 2 else []
        mn, ang = _f3()
        tk = self.taken(e) or [f]
        sides = {"left": (-f[1], f[0]), "right": (f[1], -f[0]), "rear": (-f[0], -f[1])}
        return [s for s, d in sides.items() if all(ang(d, t) >= mn for t in tk)]

    def free_side(self, e, u, opts):
        """First of opts ("flank" = near flank, "rear") that is a free angle at e for u, or None."""
        f = self.front(e)
        if f is None:
            return opts[0] if len(self.fighting(e)) < 2 else None
        mn, ang = _f3()
        tk = self.taken(e) or [f]
        for how in opts:
            d = self.side_dir(e, u, how)
            if d is not None and all(ang(d, t) >= mn for t in tk):
                return how
        return None

    def side_for(self, e, u):
        """attack_from for u on e: (True, from) when allowed, (False, None) when no free angle is left. A bound
        enemy: a free side (riders rear first, foot flank first; riders on spears or pikes only the rear). A free
        enemy: riders rear, foot the flank of pikes and phalanx units, else straight."""
        if not self.bound(e):
            how = "rear" if mounted(u) else "flank" if hard_front(e) else None
            if how is not None and (u["id"], e["id"]) in self.no_way:
                return False, None   # LR1b: FR1 finds both ways round e blocked for u
            return True, how
        if mounted(u):
            opts = ("rear",) if spearish(e) else ("rear", "flank")
        else:
            opts = ("flank", "rear")
        how = self.free_side(e, u, opts)
        if how is not None and (u["id"], e["id"]) in self.no_way:
            return False, None   # LR1b: FR1 finds both ways round e blocked for u
        return (how is not None), how

    # -- answer parts
    def attack(self, u, e, frm, text):
        d = {"unit": u["id"], "action": "attack", "target": e["id"]}
        if frm:
            d["attack_from"] = frm
        d["seconds"] = CAV_S if mounted(u) else FOOT_S
        self.dirs.append(d)
        self.used.add(u["id"])
        self.hits[e["id"]] = self.hits.get(e["id"], 0) + 1
        sd = self.side_dir(e, u, frm) if self.bound(e) and not javelin(u) else None   # shooters take no side
        if sd is not None:
            self.sides.setdefault(e["id"], []).append(sd)
        self.parts.append(text)

    def helper(self, e, near, prefer=(), reason="", riders_only=False):
        """The best free own unit for an attack on e: (unit, attack_from) or None. riders_only (LV5): no foot unit
        leaves its place."""
        b = self.bound(e)
        cands = []
        for u in self.own.values():
            if u.get("general") or not self.free(u, e) or _dist(u, e) > near:
                continue
            if riders_only and not mounted(u):
                continue
            if u["id"] == self.escort and self.threats:
                continue    # never strip the escort while one of his free shock riders is not bound
            r = self.res(u, e)
            if mounted(u):
                if javelin(u):
                    continue        # javelins never into own melee, no charge with ammunition (missile.7)
                if mounted(e) and not b:
                    continue        # rider on a free rider: CH1 decides (cavalry.14)
                if spearish(e) and not b:
                    continue        # cavalry.4: spears and pikes only bound, from the rear
                if not b and r in BAD_CAV:
                    continue
            else:
                held = mounted(e) and plain_spear(u) and bool(self.fighting(e))   # spears.16: a rider bound in melee
                if u.get("missile") or (mounted(e) and not held) or (self.catch(u, e) == "n" and not held) \
                        or r == "never":
                    continue        # missile foot never melees; foot never after riders or what it cannot catch
                if u.get("block"):
                    continue        # LV3b, spears.15 (BA1): a block member's attack moves the whole block straight ahead
                if not b and (r not in GOOD or e.get("pike")):
                    continue        # an unbound enemy only when the unit wins or is even; pikes only bound
            ok, frm = self.side_for(e, u)
            if not ok:
                continue            # LV4 (common.11): every side of e is taken (front by the binder, F3 two angles)
            cands.append(((0 if u["id"] in prefer else 1, 1 if mounted(u) else 0, round(_dist(u, e)), u["id"]),
                          u, frm))
        if not cands:
            return None
        _k, u, frm = min(cands, key=lambda c: c[0])
        return u, frm

    def safe_spot(self, u, foe):
        rest = [x for x in self.own.values() if x["id"] != u["id"]]
        c = _cent(rest) or _pos(u)
        ec = _cent(self.his.values())
        if c is None or ec is None:
            return None
        fx, fz = ec[0] - c[0], ec[1] - c[1]
        n = math.hypot(fx, fz) or 1.0
        fx, fz = fx / n, fz / n
        lx, lz = fz, -fx     # right when looking at the enemy
        p = _pos(u)
        off = (p[0] - c[0]) * lx + (p[1] - c[1]) * lz
        if abs(off) < 20 and foe is not None and _pos(foe):
            off = (p[0] - _pos(foe)[0]) * lx + (p[1] - _pos(foe)[1]) * lz
        side = -1.0 if off < 0 else 1.0
        spot = None
        for k in range(4):
            back = SAFE_BACK_M + 60.0 * k
            spot = (c[0] + lx * side * SAFE_SIDE_M - fx * back, c[1] + lz * side * SAFE_SIDE_M - fz * back)
            if all(_dist({"pos": spot}, e) >= SAFE_FOE_M for e in self.his.values()):
                break
        return (int(round(spot[0])), int(round(spot[1])))

    # -- rules
    def r1_escape(self):
        for uid, reason, foe in self.ev["broken"]:
            u = self.own.get(uid)
            if u is None or uid in self.used or "failed" not in reason:
                continue
            if self.in_melee(u) or any(_dist(u, e) < MELEE_M for e in self.his.values()):
                continue    # nobody in melee turns its back (cavalry.18, foot.2)
            if not (mounted(u) or u.get("missile")):
                continue    # foot keeps its place, the engine leads
            if u.get("role") in ("line1", "line2") and self.phase not in ("engage", "pursuit"):
                continue    # set_directives ignores march orders of line units before contact
            if WD.WD3_ON and u.get("evading"):
                continue    # WD3: SV1 already runs its evade (MD1 break off), no second move
            spot = self.safe_spot(u, self.his.get(foe))
            if spot is None:
                continue
            self.dirs.append({"unit": uid, "action": "move", "x": spot[0], "z": spot[1], "seconds": MOVE_S})
            self.used.add(uid)
            self.parts.append("%s leaves the lost fight%s for (%d, %d)" % (
                uid, (" with %s" % foe) if foe else "", spot[0], spot[1]))

    def r2_general(self):
        eg = next((e for e in self.his.values() if e.get("general")), None)
        if eg is None or self.fleeing(eg) or not self.bound(eg):
            return
        cands = [u for u in self.own.values() if melee_rider(u) and self.free(u, eg)
                 and self.res(u, eg) != "never" and self.catch(u, eg) != "n" and self.side_for(eg, u)[0]]
        if cands:
            u = min(cands, key=lambda u: (_dist(u, eg), u["id"]))
            frm = self.side_for(eg, u)[1] or "rear"   # LV4: rear first, else a free near flank (common.11)
            by = self.fighting(eg) or sorted(x["id"] for x in self.own.values() if _dist(x, eg) < CONTACT_M)
            self.attack(u, eg, frm, "%s hits his general %s in the %s while %s binds him" % (
                u["id"], eg["id"], frm, ", ".join(by[:2])))

    def r3_won(self):
        if not self.won:
            return
        foot = [e for e in self.his.values() if not mounted(e) and self.bound(e) and not self.fleeing(e)]
        if not foot:
            return
        t = max(foot, key=lambda e: (len(self.fighting(e)), _brk(e), -int(e.get("men") or 0), e["id"]))

        def chasing(u):
            d = u.get("directive") or {}
            x = self.his.get(d.get("target"))
            return x is None or self.fleeing(x) or not self.bound(x)
        base = list(self.sides.get(t["id"], []))

        def side(u):
            """LV4 (common.11): the won charge rides in together (gold plan 6: two riders in one rear), but only into a
            side the units already on t leave free (rear first, else the near flank)."""
            mine = self.sides.get(t["id"])
            self.sides[t["id"]] = list(base)
            ok, how = self.side_for(t, u)
            self.sides[t["id"]] = mine if mine is not None else []
            return how if ok else None
        riders = sorted((u for u in self.own.values() if melee_rider(u) and self.free(u, t, override=chasing(u))
                         and side(u)), key=lambda u: (_dist(u, t), u["id"]))[:2]
        for u in riders:
            frm = side(u)
            self.attack(u, t, frm, "%s rides into the %s of %s" % (u["id"], frm, t["id"]))
        g = self.general()
        if len(riders) >= 2:    # at most two in one rear: the general then needs a side still free after them
            base = list(self.sides.get(t["id"], []))
        if g is not None and mounted(g) and not shaken(g) and _dist(g, t) <= GEN_JOIN_M \
                and self.free(g, t, override=chasing(g)) and side(g):
            near = [e for e in self.his.values() if e.get("class") in SHOCK_CLS and not self.bound(e)
                    and not self.fleeing(e) and _dist(e, g) < THREAT_M]
            if not near:
                frm = side(g)
                self.attack(g, t, frm, "%s joins in the %s of %s" % (g["id"], frm, t["id"]))
        if self.dirs:
            self.parts.insert(0, "won: no chase of a fleeing unit, the last bound foot %s breaks" % t["id"])

    def r4_bind(self):
        fights = [u for u in self.own.values() if self.in_melee(u)
                  or any(_dist(u, e) < CONTACT_M for e in self.his.values())]
        free_shock = [e for e in self.his.values() if (e.get("class") in SHOCK_CLS or (e.get("general") and mounted(e)))
                      and not self.bound(e) and not self.fleeing(e)]
        bound_now = set()
        for e in sorted(free_shock, key=lambda e: (min([_dist(e, f) for f in fights] or [1e9]), e["id"])):
            if not fights or min(_dist(e, f) for f in fights) > BIND_M:
                continue
            cands = [u for u in self.own.values() if javelin(u) and not u.get("general") and self.free(u, e)
                     and self.res(u, e) not in BAD_CAV]
            if cands:
                u = min(cands, key=lambda u: (_dist(u, e), u["id"]))
                self.attack(u, e, None, "%s binds %s with javelins so it cannot charge" % (u["id"], e["id"]))
                bound_now.add(e["id"])
        self.threats = [e["id"] for e in free_shock if e["id"] not in bound_now]

    def r5_helpers(self, again=False):
        """again False: one helper per attacker fought by fewer than two own units, over all outnumbered units; again
        True (LV4, common.11, after rule 6): more helpers on the same attackers while free sides are left."""
        outs = [(a, es) for a, es, _f in self.ev["out"]]
        seen = {a for a, _es in outs}
        for u in sorted(self.own.values(), key=lambda u: u["id"]):
            es = sorted(x for a, x in self.melee if a == u["id"])
            if len(es) >= 2 and u["id"] not in seen:
                outs.append((u["id"], es))
        prefer = [x for x in self.ev["idle"]]
        for a, es in outs:
            pair = self.opp.get(a)
            order = [e for e in es if e != pair] + [e for e in es if e == pair]
            for eid in order:
                e = self.his.get(eid)
                if e is None or self.fleeing(e) or not self.bound(e):
                    continue
                if not again and (self.hits.get(eid) or len(self.fighting(e)) >= 2):
                    continue    # first pass as before LV4: one helper while fewer than two own units fight it
                while True:     # the helper call refuses a unit without a free angle at e (F3 two angles)
                    h = self.helper(e, HELP_M, prefer)
                    if not h:
                        break
                    u, frm = h
                    self.attack(u, e, frm, "%s hits %s%s to relieve %s" % (
                        u["id"], e["id"], (" in the %s" % frm) if frm else "", a))
                    if not again:
                        break

    def r6_finish(self, hold=False):
        """hold (LV5, the whole picture says losing): the foot holds the line, only riders finish."""
        for e in sorted(self.his.values(), key=lambda e: (-_brk(e), e["id"])):
            if not shaken(e) or self.fleeing(e) or self.hits.get(e["id"]):
                continue    # LV4: no two unit cap; the helper call needs a free side of a bound enemy (common.11)
            h = self.helper(e, FINISH_M, self.ev["idle"], riders_only=hold)
            if h:
                u, frm = h
                self.attack(u, e, frm, "%s finishes the shaken %s%s" % (u["id"], e["id"],
                                                                         (" from the %s" % frm) if frm else ""))

    def r7_ability(self):
        ab = self.sit.get("abilities") or {}
        g = self.general()
        if g is None or not ab:
            return
        near = [u for u in self.own.values() if u["id"] != g["id"] and _dist(u, g) <= REACH_M]
        rout = [r for r in (self.sit.get("routing") or {}).get("own") or [] if _dist(r, g) <= REACH_M]
        pick = None
        if (rout or any(_brk(u) >= RALLY_BREAK for u in near)) and ab.get("rally"):
            pick = "rally"
        elif any(self.in_melee(u) and shaken(u) for u in near) and ab.get("inspire"):
            pick = "inspire"
        if pick:
            self.dirs.append({"unit": g["id"], "action": "ability", "ability": pick})
            self.parts.append("%s uses %s for the wavering units near him" % (g["id"], pick))

    def answer(self):
        self.r1_escape()
        self.r2_general()
        self.r3_won()
        self.r4_bind()
        import twai_sitprofile as SPF
        self.r5_helpers()
        self.r6_finish(hold=bool(self.pf and SPF.hold_line(self.pf)))   # LV5: losing, the foot holds the line
        self.r5_helpers(again=True)   # LV4: free sides left after the finish rule (common.11 stays, LV5 weighs not)
        self.r7_ability()
        if self.parts:
            intent = "Local review: " + "; ".join(self.parts) + "."
        else:
            intent = "Local review: the plan stays, the engine leads."
        return {"intent": intent, "keep_plan": True, "directives": self.dirs}


def review(sit, why):
    """Answer in Claude's format from a situation dict and the why reasons. Pure: same input, same answer."""
    return _Review(sit, list(why or [])).answer()


# ---------------------------------------------------------------- 3. live situation

def _lp():
    import twai_localplan as LP
    return LP


def situation(tac, st):
    """LV1's situation plus the live keys of the module docstring."""
    sit = _lp().situation(tac, st)
    now = st.get("tick") or 0
    by = st["by_id"]
    own, foes = tac.own(st), tac.foes(st)
    h1 = getattr(tac, "h1", None)
    cav = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
    for side, us, others in (("own", sit["own"], foes), ("his", sit["his"], own)):
        for d in us:
            u = by.get(d["id"])
            if u is None:
                continue
            d["melee_with"] = sorted(x["id"] for x in others if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < MELEE_M)
            d["mounted"] = tac.db.role_of(u) in cav
            if h1 is not None and h1.level(d["id"]) is not None:
                d["state"] = {"word": h1.label(d["id"]), "break": h1.score(d["id"]), "morale": h1.band(d["id"])}
            m = tac.motion(d["id"])
            if m:
                d["motion"] = {"moving": m[0] >= 0.5, "speed": round(m[0], 1), "brg": int(round(m[1]))}
            if side == "own":
                d["role"] = tac.roles.get(d["id"])
                d["idle"] = int(tac.idle_for(d["id"]))
                if WD.evading(tac, d["id"]):
                    d["evading"] = True   # WD3: SV1 runs its evade (LR1 rule 1 gives no directive)
                dv = (getattr(tac, "directives", None) or {}).get(d["id"])
                if dv:
                    d["directive"] = {"action": dv[0].get("action"), "target": dv[0].get("target"),
                                      "left_s": max(0, int(dv[1] - now)), "age_s": int(now - dv[2])}
    sp = getattr(tac, "sp", None) or {}
    ver = getattr(tac, "verdict", None)
    ind = getattr(ver, "ind", None) or {}
    sit.update({"tick": now, "phase": getattr(tac, "phase", None),
                "battle_state": {"label": getattr(ver, "level", None),
                                 "balance": [int(round(ind["balance"])), int(round(100 - ind["balance"]))]
                                 if ind.get("balance") is not None else None,
                                 # LV5: percent of each army lost per minute (the briefing's lost per minute) and trend
                                 "lost_per_minute": [round(float(ind.get("rate_own") or 0.0), 1),
                                                     round(float(ind.get("rate_foe") or 0.0), 1)] if ind else None,
                                 "trend": round(float(ind["trend"]), 1) if ind.get("trend") is not None else None},
                "opposite": dict(sp.get("opposite") or {}), "escort": sp.get("escort"),
                "abilities": _abilities(tac, now),
                "lr1b_no_way": _lr1b_no_way(tac, st, own, foes) if LR1B_ON else [],
                "routing": {k: [{"id": u["id"], "pos": [round(float(u["x"]), 1), round(float(u["z"]), 1)],
                                 "men": int(u["men"])} for u in st["units"]
                                if u["side"] == s and u.get("routing") and u["men"] > 0 and u["kind"] != "ship"]
                            for k, s in (("own", "A"), ("his", "E"))}})
    return sit


def _lr1b_no_way(tac, st, own, foes):
    """LR1b: [own id, enemy id, blocker ids] for every pair where FR1 (twai_flankround.ways_blocked, the executor's
    own both-ways-round test) finds no free way round the enemy block."""
    import twai_flankround as FR
    out = []
    for e in foes:
        if not FR.kind_db(tac.db, e.get("type")):
            continue
        for u in own:
            by = FR.ways_blocked(tac.db, u, e, st, "rear")
            if by:
                out.append([u["id"], e["id"], by])
    return out


def _lr1b_log(cmdr, sit, why, ans):
    """LR1b: one line per side attack the review would have given without the way check."""
    nw = {(a, e): by for a, e, by in sit.get("lr1b_no_way") or ()}
    if not nw:
        return
    plain = review(dict(sit, lr1b_no_way=[]), why)
    now = {d["unit"]: d for d in ans.get("directives") or []}
    for d in plain.get("directives") or []:
        by = nw.get((d["unit"], d.get("target")))
        if not by or not d.get("attack_from"):
            continue
        n = now.get(d["unit"])
        alt = ("now %s" % _dtext(n)) if n else "no directive for %s" % d["unit"]
        cmdr.log("LR1b: no %s charge for %s on %s (both ways round blocked by %s), %s" % (
            d["attack_from"], d["unit"], d["target"], ", ".join(by), alt))


def _lr1b_end(cmdr, st, s):
    """LR1b: LR1's own directives (marked "_lr1b") end at their time; tactics would extend an attack while its
    target fights (up to the start plan's 90 s). The end is the until of the first sight of each directive."""
    if not LR1B_ON:
        return
    try:
        tac, now = cmdr.tac, st.get("tick") or 0
        dirs = getattr(tac, "directives", None) or {}
        ends = s.setdefault("ends", {})
        for uid in [k for k in ends if k not in dirs]:
            del ends[uid]
        for uid, (d, until, _t0) in list(dirs.items()):
            if not d.get("_lr1b"):
                continue
            if uid not in ends or ends[uid][0] is not d:
                ends[uid] = (d, until)
            if now > ends[uid][1]:
                dirs.pop(uid, None)
                del ends[uid]
                cmdr.log("LR1b: %s directive %s %s ends at its time (%s s), back to the engine" % (
                    uid, d.get("action"), d.get("target") or "", d.get("seconds")))
    except Exception as ex:  # noqa
        cmdr.log("LR1b error: %s: %s" % (type(ex).__name__, ex))


def _abilities(tac, now):
    ga = getattr(tac, "gabil", None)
    if ga is None:
        return None
    try:
        import twai_genabil as GA
        return {n: ga.pick(n, now) is not None for n, keys in sorted(GA.NAMES.items())
                if any(k in ga.avail for k in keys)}
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- 4. live part (called by twai_localplan.step)

def _state(cmdr):
    return cmdr.__dict__.setdefault("_lr1", {"start": False, "rt": None, "err": 0, "off": None, "n": 0})


def _triggers(cmdr, st, s):
    """C0r at level easy: twai_reviewtrig's flank, swing and losses checks with their own state (RT itself is active
    only at normal and hard and stays unchanged). One "Battle state change: ..." reason when allowed. No credit: a
    local review costs nothing, the timed review stays."""
    import twai_reviewtrig as RT
    tac, now = cmdr.tac, st.get("tick")
    if now is None:
        return
    rs = s["rt"] = s["rt"] or RT._State()
    hits = []
    for kind, fn in (("flank", lambda: RT.check_flank(tac, st, rs)), ("swing", lambda: RT.check_swing(tac, st, rs, now)),
                     ("losses", lambda: RT.check_losses(tac, st, rs, now))):
        try:
            r = fn()
        except Exception:  # noqa
            r = None
        if r:
            hits.append((kind, r))
    if not hits or getattr(tac, "phase", None) == "deploy":
        return
    last = getattr(tac, "last_ask", None)
    if last is None or now - last < RT.GAP_S or rs.count >= RT.TRIG_MAX:
        return
    for kind, (r, commit) in hits:
        if now - rs.last.get(kind, -10 ** 9) < RT.COOLDOWN_S:
            continue
        commit()
        rs.last[kind] = now
        rs.count += 1
        tac.ask(RT.REASON + r)
        cmdr.log("LR1: early review (%s): %s (%d/%d)" % (kind, r, rs.count, RT.TRIG_MAX))
        return


def _forecast(cmdr, tac, st, ans):
    """Live only: an attack of a melee rider (or the general) on a rider is a long fight: the GN1 forecast
    (twai_forecast.decide, ratio 1.2 with mates, 2.0 alone) must say go, else the directive is dropped. An attack of
    the general must pass GN2 (twai_genradius.start_ok: 100 m from his place, nobody cuts off his way back), which GW3
    would refuse later anyway (iv3 scene 4: a won rear charge 338 m away)."""
    import twai_forecast as FC
    import twai_genradius as GR
    cav = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
    own, foes = tac.own(st), tac.foes(st)
    keep = []
    for d in ans.get("directives") or []:
        u, x = st["by_id"].get(d.get("unit")), st["by_id"].get(d.get("target") or "")
        if d.get("action") == "attack" and u is not None and x is not None and tac.is_general(u) \
                and not GR.start_ok(tac, st, u, (x["x"], x["z"]), foes, "LR1 attack on %s" % x["id"], skip=x["id"]):
            cmdr.log("LR1:    %s attack %s dropped: GN2 refuses the job for the general" % (u["id"], x["id"]))
            continue
        if d.get("action") == "attack" and u is not None and x is not None and tac.eff_role(u) in cav \
                and tac.eff_role(u) != "missile_cav" and tac.db.role_of(x) in cav:
            mates = tuple(o["unit"] for o in ans["directives"] if o is not d and o.get("target") == d.get("target"))
            go, r = FC.decide(tac, st, u, x, foes, own, mates=mates, who="LR1")
            if not go:
                cmdr.log("LR1:    %s attack %s dropped: GN1 forecast ratio %.1f, no go" % (u["id"], x["id"], r))
                continue
        if d.get("action") == "attack" and u is not None and x is not None and CSP.SP2_FIELD_ON:   # SP2 fix 15.12.
            mates = tuple(o["unit"] for o in ans["directives"] if o is not d and o.get("target") == d.get("target"))
            if not CSP.spear_ok(tac, st, u, x, mates, "LR1")[0]:   # rider on spear foot: free, thrown out, forecast
                cmdr.log("LR1:    %s attack %s dropped: spear gate (SP2)" % (u["id"], x["id"]))
                continue
        keep.append(d)
    ans["directives"] = keep
    return ans


def _dtext(d):
    if d.get("action") == "move":
        return "%s move to (%s, %s) for %s s" % (d["unit"], d.get("x"), d.get("z"), d.get("seconds"))
    if d.get("action") == "ability":
        return "%s ability %s" % (d["unit"], d.get("ability"))
    return "%s %s %s%s for %s s" % (d["unit"], d.get("action"), d.get("target") or "",
                                    (" from the %s" % d["attack_from"]) if d.get("attack_from") else "", d.get("seconds"))


def step(cmdr, st):
    """Every tick after the local start plan (twai_localplan.step): a local review when want_claude says so.
    True when a review was applied."""
    if not LR1_ON or getattr(cmdr, "level", None) != "easy":
        return False
    s = _state(cmdr)
    _lr1b_end(cmdr, st, s)   # LR1b: LR1's directives end at their time
    if s["off"]:
        return False
    tac = cmdr.tac
    try:
        now = st.get("tick") or 0
        if not s["start"]:
            s["start"] = True
            tac.asked(now, st)   # the local start plan stands for Claude's start plan: the review clock starts
            return False
        ok, why_not = _lp().plain_field(tac)
        if not ok:
            s["off"] = why_not
            cmdr.log("LR1: no more local reviews (%s)" % why_not)
            return False
        _triggers(cmdr, st, s)
        want, why = tac.want_claude(now, st)
        if not want:
            return False
        tac.asked(now, st)
        sit = situation(tac, st)
        ans = _forecast(cmdr, tac, st, review(sit, why))
        answer = json.loads(json.dumps(ans))   # set_plan may change what it gets; the log keeps the answer
        if LR1B_ON:
            for d in ans.get("directives") or []:
                d["_lr1b"] = True   # LR1b: _lr1b_end ends it at its time
        # an empty answer changes nothing: no set_plan (a keep_plan review resets the PT1 opposite and escort locks
        # and raises calm; iv3 scene 4 showed 3 more I7 hits after such a no-op review at t=70)
        warn = WD.local_set_plan(tac, ans, st, "LR1") if ans.get("directives") else []   # WD3: no white flag
        try:
            import twai_plancheck as PTC
            PTC.answered(tac, st)   # as Commander.collect: the ask gap counts from the answer
        except Exception:  # noqa
            pass
        lp = cmdr.__dict__.setdefault("_lp1", {"done": True, "t0": None, "n": 0})
        lp["n"] = int(lp.get("n") or 0) + 1
        s["n"] += 1
        cmdr.log("LR1: local review (%s): %s" % ("; ".join(str(w) for w in why), answer.get("intent", "")))
        line, prof = __import__("twai_sitprofile").log_line(sit, "review")   # LV5
        if line:
            cmdr.log(line)
            sit = dict(sit, profile=prof)   # the plans log record keeps the raw values
        for d in answer.get("directives") or []:
            cmdr.log("LR1:    " + _dtext(d))
        if LR1B_ON:
            _lr1b_log(cmdr, sit, why, answer)
        for w in warn:
            cmdr.log("LR1:    Note: " + w)
        _record(cmdr, st, sit, answer, warn, lp["n"], why)
        return True
    except Exception as ex:  # noqa
        s["err"] += 1
        cmdr.log("LR1 error: %s: %s" % (type(ex).__name__, ex))
        if s["err"] >= LR1_ERR_MAX:
            s["off"] = "errors"
            cmdr.log("LR1: %d errors, no more local reviews in this battle (the engine leads)" % s["err"])
        return False


def _record(cmdr, st, sit, answer, warn, n, why):
    """One plans log line as Commander.collect writes it, plus source "local" and the situation (as LP1)."""
    path = getattr(cmdr, "plan_log", None)
    if not path:
        return
    rec = {"plan": n, "time": time.strftime("%H:%M:%S"), "asked_tick": st.get("tick"), "tick": st.get("tick"),
           "latency": 0.0, "why": [str(w) for w in why], "briefing": "", "answer": answer, "warnings": list(warn),
           "tokens": {"cache_read_input_tokens": None, "cache_creation_input_tokens": None, "output_tokens": None},
           "source": "local", "situation": sit}
    append_json_line(path, rec)   # P2b T17 M7
