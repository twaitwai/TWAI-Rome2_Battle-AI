"""twai_verdict.py - H6: battle state in percent of both armies and the decision "lost" (2026-11-10).

Owner 09.11. 23:26 (session 20261109_222132: "battle hopeless" came minutes after the line broke, when nobody could
get away any more): the decision must not look at foot only (cavalry armies would flee too early) and not at numbers of
men (armies differ in size). It follows from the coherence of the lines, the losses per time of both armies compared and
the balance of power; one army clearly ahead in a combination of these = hopeless.

Everything is a share (percent) of an army's own starting power. Power of a unit = men x value per man (cost / full
size from the unit data), so 75 horsemen weigh more than 75 levy spears and every arm counts.

Three core indicators, each votes -2 .. +2 (minus = against us):
  A strength   share of the own starting power that still fights against the enemy's share (each army in percent of
               itself, so a cheap big army and a small costly one compare fairly). Fighting = on the field, not routing.
  B exchange   share of the own army killed per minute against the enemy's share (window RATE_S).
  C coherence  share of the line body (melee foot, by starting power) that still stands: on the field, not routing,
               not enveloped (enemies in contact on opposite sides or in its back). An army with less than BODY_MIN of
               its power in melee foot has no line: C does not vote for it. Gaps between line units are not measured
               yet (they come with the gap finder of package H2).
Modifiers, each -1 .. +1: balance of power (own fighting power / both, the bar of the game) clearly on one side, general
gone on one side only, free power (units out of contact) on one side only, trend of the balance over RATE_S.
Levels: won, ahead, even, behind, critical, lost. "lost" = a very clear disadvantage in a combination: at least
LOST_CLEAR core indicators vote -2 and none votes for us, or the balance alone is at BAL_ROUT or less; it must hold
HOLD_S seconds and is then final. "critical": total CRIT_TOTAL or less: Claude is asked with the state line.
WD3 (twai_whiteflag.critical_ok): that total gives "critical" only with the balance at 50 or less, a falling trend or
two core votes against us; else "behind" (one loss burst at 62:38 is not critical).

The tactician calls update(tac, st) every tick and reads .lost, .level and line(). No import of twai_tactics (no
cycle). Unit data only through tac.db.get(type). The Lua bridge gives no morale, fatigue or combat state getter: all
of this is an estimate from positions, men and routing flags.
"""
import math

import twai_strength as STR1M   # STR1 fix 09.12.: per man value from stats with the global switch
import twai_giveup as GU   # GU1: give-up profile per battle type and side
import twai_genfind as GF  # NG1: "general in the fight none" for an army without a general
import twai_whiteflag as WD  # WD3: "critical" from the vote total needs the balance, the trend or two votes

ROUT_FULL_S = 60       # LOST1 fix (owner 08.12.): a unit routing this long counts as a full loss (else half, see GU1 own_losses)
RATE_S = 60            # window for loss rates and the trend (seconds = ticks)
HOLD_S = 15            # a new level must hold this long before it counts
CONTACT_M = 35.0       # enemy this close = in contact (CONTACT 25 m x 1.4 of the tactician)
ENVELOP_DEG = 150.0    # two enemies in contact this far apart in direction = enveloped (front left and front right of a
#                        unit in a line are easily 130 degrees apart seen from its centre: that is no envelopment)
LOG_EVERY_S = 30       # the state line goes to the log this often during the fight
REAR_DEG = 120.0       # one enemy in contact this far off the unit's facing = in its back
BODY_MIN = 30.0        # percent of the army's power in melee foot below which the army has no line
KEEP_CLEAR, KEEP_EDGE = 0.65, 0.85   # own fighting share / enemy fighting share at or below: -2 / -1 (mirrored)
BAL_CLEAR = 35.0       # balance at or below: modifier -1 (at or above 65: +1)
BAL_ROUT = 25.0        # balance at or below this alone = lost
RATE_MIN = 2.0         # percent per minute: below this on both sides the exchange does not vote
RATE_CLEAR, RATE_EDGE = 2.0, 1.3     # own rate / enemy rate at or above: -2 / -1 (mirrored)
COH_CLEAR, COH_EDGE = 40.0, 20.0     # coherence gap in percentage points: -2 (and own at or below COH_LOW) / -1
COH_LOW = 50.0
FREE_HAVE, FREE_NONE = 25.0, 10.0    # free power: one side at or above FREE_HAVE, the other at or below FREE_NONE
TREND_PP = 10.0        # balance moved this many percentage points in RATE_S
LOST_CLEAR = 2         # this many core indicators at -2 (and none positive) = lost
HL1_ON = True          # HL1 (session 20261111_143422: "lost" at balance 46:54 with 444 fresh reserve men 250 m behind the
#                        fight, the whole army was sent off): lost by votes counts only when the balance is also at or
LOST_BAL_MAX = 35.0    # below LOST_BAL_MAX and the own free power (fighting units out of contact, percent of the own
LOST_FREE_MAX = 10.0   # starting power) is at or below LOST_FREE_MAX; else the level is "critical" (Claude is asked, the
#                        reserve goes in). The balance alone at BAL_ROUT or less stays lost. A fallen general alone never
#                        makes a battle lost (he is a modifier, not a core indicator)
CRIT_TOTAL = -2        # total at or below = critical
LEVELS = ("lost", "critical", "behind", "even", "ahead", "won")
RANGED_ROLES = ("missile_inf", "javelin_inf", "artillery", "missile_cav")
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot", "elephant")


from twai_unitq import dist_xz as _d


from twai_unitq import ang_diff as _adiff


def _dir(a, b):
    """Bearing from unit a to unit b in degrees, 0 = +z, clockwise (as the bridge gives it)."""
    return math.degrees(math.atan2(b["x"] - a["x"], b["z"] - a["z"])) % 360.0


def _vote(x, clear, edge):
    """-2/-1/0 for x at or above clear/edge (x = how much against us)."""
    return -2 if x >= clear else -1 if x >= edge else 0


def _rout_hard(u, tick, since):
    """LOST1 fix (owner 08.12.): True when a routing unit cannot rally: the state says shattered or broken (the land
    state has no such field today, ships have one), or it has routed ROUT_FULL_S seconds in a row. Else it rallies."""
    if u.get("shattered") or u.get("broken"):
        return True
    return since is not None and tick is not None and tick - since >= ROUT_FULL_S


class Verdict:
    def __init__(self):
        self.init = {}          # id -> (side, value per man, men at first sight, is line body, is general)
        self.hist = []          # (tick, own alive %, foe alive %, balance)
        self.rout_since = {}    # LOST1 fix 08.12.: unit id -> tick it started routing (only while it routs)
        self.ind = {}           # last indicators
        self.level = "even"
        self.lost = False
        self.won = False
        self.cand = ("even", 0)
        self.said = None
        self.last_log = None
        self.broken = False

    # ------------------------------------------------------------------ unit values
    @staticmethod
    def _vpm(tac, u):
        if STR1M.STR1_ON and STR1M.STR1_GLOBAL_ON and getattr(tac, "power", None) is not None:   # STR1b: a stub without power keeps cost
            return tac.power(u) / max(1.0, float(u.get("men") or 1))
        d = tac.db.get(u["type"]) or {}
        return float(d.get("cost") or 1000.0) / max(1.0, float(d.get("men") or 100.0))

    @staticmethod
    def _role(tac, u):
        try:
            return tac.db.role_of(u)
        except Exception:
            return (tac.db.get(u["type"]) or {}).get("role") or ""

    def _register(self, tac, st):
        for u in st["units"]:
            if u.get("kind") == "ship" or u["id"] in self.init or u["men"] <= 0:
                continue
            role = self._role(tac, u)
            body = u.get("kind") != "cav" and role not in RANGED_ROLES and role not in CAV_ROLES and u.get("kind") != "ranged"
            self.init[u["id"]] = (u["side"], self._vpm(tac, u), u["men"], body, bool(tac.is_general(u)))

    # ------------------------------------------------------------------ indicators
    def measure(self, tac, st):
        """Indicators of this tick, every value in percent of the side's starting power."""
        self._register(tac, st)
        now = {u["id"]: u for u in st["units"] if u.get("kind") != "ship" and u["men"] > 0}
        tick = st.get("tick")
        for uid in [k for k in self.rout_since if not (k in now and now[k].get("routing"))]:
            del self.rout_since[uid]     # rallied or gone: the clock starts again
        for uid, u in now.items():
            if u.get("routing") and tick is not None:
                self.rout_since.setdefault(uid, tick)
        side = {"A": dict(init=0.0, fight=0.0, rout=0.0, rfull=0.0, body=0.0, coh=0.0, free=0.0, gen=False, gen_had=False),
                "E": dict(init=0.0, fight=0.0, rout=0.0, rfull=0.0, body=0.0, coh=0.0, free=0.0, gen=False, gen_had=False)}
        fighting = {"A": [], "E": []}
        for uid, u in now.items():
            if uid in self.init and not u.get("routing"):
                fighting[u["side"]].append(u)
        for uid, (s, vpm, men0, body, gen) in self.init.items():
            r = side[s]
            p0 = vpm * men0
            r["init"] += p0
            r["gen_had"] = r["gen_had"] or gen
            if body:
                r["body"] += p0
            u = now.get(uid)
            if u is None:
                continue                      # dead or off the field
            p = vpm * min(u["men"], men0)
            if u.get("routing"):
                r["rout"] += p
                if _rout_hard(u, tick, self.rout_since.get(uid)):
                    r["rfull"] += p      # cannot rally (shattered or routing too long): counts fully as a loss
                continue
            r["fight"] += p
            r["gen"] = r["gen"] or gen
            other = "E" if s == "A" else "A"
            touch = [e for e in fighting[other] if _d(u, e) < CONTACT_M]
            if not touch:
                r["free"] += p
            if body:
                dirs = [_dir(u, e) for e in touch]
                env = any(_adiff(dirs[i], dirs[j]) >= ENVELOP_DEG for i in range(len(dirs)) for j in range(i + 1, len(dirs)))
                rear = u.get("bearing") is not None and any(_adiff(u["bearing"], x) >= REAR_DEG for x in dirs)
                if not env and not rear:
                    r["coh"] += p
        out = {}
        for s, k in (("A", "own"), ("E", "foe")):
            r = side[s]
            i = max(r["init"], 1e-9)
            out[k] = {"fight": 100.0 * r["fight"] / i, "rout": 100.0 * r["rout"] / i, "rout_full": 100.0 * r["rfull"] / i,
                      "dead": max(0.0, 100.0 * (1.0 - (r["fight"] + r["rout"]) / i)),
                      "free": 100.0 * r["free"] / i, "body": 100.0 * r["body"] / i,
                      "coh": 100.0 * r["coh"] / r["body"] if r["body"] > 0 else None,
                      "general": r["gen"], "general_had": r["gen_had"], "power": r["fight"]}
        tot = out["own"]["power"] + out["foe"]["power"]
        out["balance"] = 100.0 * out["own"]["power"] / tot if tot > 0 else 50.0
        return out

    def _rates(self, tick):
        """Share of each army killed per minute and the balance change, both over RATE_S."""
        old = [h for h in self.hist if tick - h[0] >= RATE_S]
        ref = old[-1] if old else (self.hist[0] if self.hist else None)
        if ref is None or tick - ref[0] < 10:
            return 0.0, 0.0, 0.0
        cur = self.hist[-1]
        m = (tick - ref[0]) / 60.0
        return max(0.0, ref[1] - cur[1]) / m, max(0.0, ref[2] - cur[2]) / m, cur[3] - ref[3]

    # ------------------------------------------------------------------ decision
    def judge(self, ind):
        """Votes and the level they give. Returns (level, core votes dict, modifier votes dict)."""
        own, foe = ind["own"], ind["foe"]
        b = ind["balance"]
        ko, kf = max(own["fight"], 0.1), max(foe["fight"], 0.1)
        core = {"strength": _vote(kf / ko, 1.0 / KEEP_CLEAR, 1.0 / KEEP_EDGE) or -_vote(ko / kf, 1.0 / KEEP_CLEAR, 1.0 / KEEP_EDGE)}
        ro, rf = ind["rate_own"], ind["rate_foe"]
        ex = 0
        if max(ro, rf) >= RATE_MIN:
            ex = _vote(ro / max(rf, 0.1), RATE_CLEAR, RATE_EDGE) or -_vote(rf / max(ro, 0.1), RATE_CLEAR, RATE_EDGE)
        core["exchange"] = ex
        co = 0
        oc = own["coh"] if own["body"] >= BODY_MIN else None
        fc = foe["coh"] if foe["body"] >= BODY_MIN else None
        if oc is not None and fc is not None:
            gap = fc - oc
            if gap >= COH_CLEAR and oc <= COH_LOW:
                co = -2
            elif gap >= COH_EDGE:
                co = -1
            elif -gap >= COH_CLEAR and fc <= COH_LOW:
                co = 2
            elif -gap >= COH_EDGE:
                co = 1
        elif oc is not None and oc <= COH_LOW - 20:
            co = -1                          # our line is gone, he has none to compare (cavalry army)
        elif fc is not None and fc <= COH_LOW - 20:
            co = 1
        core["coherence"] = co
        mod = {"balance": -1 if b <= BAL_CLEAR else 1 if b >= 100.0 - BAL_CLEAR else 0, "general": 0, "free": 0, "trend": 0}
        if own["general_had"] and foe["general_had"] and own["general"] != foe["general"]:
            mod["general"] = 1 if own["general"] else -1
        if own["free"] >= FREE_HAVE and foe["free"] <= FREE_NONE:
            mod["free"] = 1
        elif foe["free"] >= FREE_HAVE and own["free"] <= FREE_NONE:
            mod["free"] = -1
        if abs(ind["trend"]) >= TREND_PP:
            mod["trend"] = 1 if ind["trend"] > 0 else -1
        total = sum(core.values()) + sum(mod.values())
        neg = all(v <= 0 for v in core.values())
        posi = all(v >= 0 for v in core.values())
        by_votes = neg and sum(1 for v in core.values() if v == -2) >= LOST_CLEAR
        held = HL1_ON and by_votes and not (b <= LOST_BAL_MAX and own["free"] <= LOST_FREE_MAX)   # HL1: not yet hopeless
        lost = b <= BAL_ROUT or (by_votes and not held)
        if lost and not (GU.allows(getattr(self, "giveup", None), ind)   # GU1: lost needs balance AND own losses
                         and getattr(self, "contact_ok", True)):          # GU2: and the first contact + 120 s
            lost, held = False, held or by_votes                           # (profile); by votes: critical
        if lost:
            lvl = "lost"
        elif held:
            lvl = "critical"
        elif b >= 100.0 - BAL_ROUT or (posi and sum(1 for v in core.values() if v == 2) >= LOST_CLEAR):
            lvl = "won"
        elif total <= CRIT_TOTAL and WD.critical_ok(b, core, mod):   # WD3: one loss burst at a good balance: behind
            lvl = "critical"
        elif total >= -CRIT_TOTAL:
            lvl = "ahead"
        elif total < 0:
            lvl = "behind"
        else:
            lvl = "even"
        return lvl, core, mod

    def update(self, tac, st, shadow=False):
        """Per tick. Measures, judges, keeps a level only after HOLD_S, logs and asks Claude on a change. shadow: only
        measure and log (no question to Claude; the caller takes no decision from it). Never raises: a fault is logged
        once and the old level stays."""
        if self.broken:
            return self.level
        try:
            return self._update(tac, st, shadow)
        except Exception as e:      # a running battle must not stop because of the estimate
            self.broken = True
            tac.log("Battle state: switched off after an error (%s: %s)" % (type(e).__name__, e))
            return self.level

    def _update(self, tac, st, shadow):
        tick = st["tick"]
        ind = self.measure(tac, st)
        alive_o = ind["own"]["fight"] + ind["own"]["rout"]
        alive_f = ind["foe"]["fight"] + ind["foe"]["rout"]
        self.hist.append((tick, alive_o, alive_f, ind["balance"]))
        if len(self.hist) > RATE_S + 30:
            del self.hist[:len(self.hist) - RATE_S - 30]
        ind["rate_own"], ind["rate_foe"], ind["trend"] = self._rates(tick)
        self.giveup = GU.profile(tac)   # GU1: give-up profile of the battle (kind, side)
        GU.track_contact(tac, st, ind)   # GU2 (owner 13.12.): the first contact, for the 120 s gate
        self.contact_ok = GU.contact_ok(tac, st)
        lvl, core, mod = self.judge(ind)
        ind["core"], ind["mod"] = core, mod
        self.ind = ind
        if self.lost or getattr(tac, "phase", None) not in ("engage", "pursuit"):
            return self.level
        if lvl != self.cand[0]:
            self.cand = (lvl, tick)
        tag = "(shadow, no effect) " if shadow else ""
        if lvl != self.level and tick - self.cand[1] >= HOLD_S:
            self.level = lvl
            self.lost = lvl == "lost"
            self.won = lvl == "won"
            if self.said != lvl:
                self.said = lvl
                self.last_log = tick
                tac.log(tag + self.line())
                if lvl in ("critical", "lost", "won") and not shadow:
                    tac.ask(("Battle hopeless: " if lvl == "lost" else "Battle state %s: " % lvl) + self.short())
        elif self.last_log is None or tick - self.last_log >= LOG_EVERY_S:
            self.last_log = tick
            tac.log(tag + self.line())
        return self.level

    # ------------------------------------------------------------------ text
    def short(self):
        i = self.ind
        if not i:
            return "no data"
        return "balance %d:%d, losses per minute %.1f %% against %.1f %%, line %s against %s" % (
            round(i["balance"]), round(100 - i["balance"]), i["rate_own"], i["rate_foe"],
            self._pc(i["own"]["coh"]), self._pc(i["foe"]["coh"]))

    @staticmethod
    def _pc(v):
        return "-" if v is None else "%d %%" % round(v)

    def line(self):
        """One line for the log and the briefing. All numbers are percent of each army's starting power."""
        i = self.ind
        if not i:
            return "Battle state: no data"
        o, f = i["own"], i["foe"]
        votes = ", ".join("%s %+d" % (k, v) for k, v in list(i["core"].items()) + list(i["mod"].items()) if v)
        return ("Battle state %s (percent of each army's starting power; you / enemy): balance of power %d:%d; "
                "fighting %d / %d; routing %d / %d; dead or gone %d / %d; lost per minute %.1f / %.1f; "
                "line coherence %s / %s; free (not in contact) %d / %d; general in the fight %s / %s; votes: %s" % (
                    self.level.upper(), round(i["balance"]), round(100 - i["balance"]), round(o["fight"]), round(f["fight"]),
                    round(o["rout"]), round(f["rout"]), round(o["dead"]), round(f["dead"]), i["rate_own"], i["rate_foe"],
                    self._pc(o["coh"]), self._pc(f["coh"]), round(o["free"]), round(f["free"]),
                    GF.gen_word(o), GF.gen_word(f), votes or "none"))   # NG1: yes / no, or none (switch off: yes / no)
