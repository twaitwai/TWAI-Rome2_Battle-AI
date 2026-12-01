"""twai_report.py - situation report for Claude and detection of when to replan.

The report is a short text built from twai_state.txt. It contains only enemies the AI really sees
(field visible_to_enemy of bridge 4). Enemies seen earlier are listed below with their last position
and age. This keeps the AI fair: it knows nothing a human commander would not know.

Replanning after the model (server.py): base cycle 8 s, 4 s when under 200 m from the enemy, only on a
change, at the latest every 30 s (every 12 s under 200 m), immediately on fast losses under fire (at most
every 20 s).

2026-11-04 night: "enemy under 200 m" alone no longer triggers a plan. Before, that was true from the
deployment on, Claude planned every 2 to 4 s (98 plans in 8 minutes), and every plan re-issued the units.

2026-11-04 late (run 21:55): After that, losses triggered almost every plan (69 plans in 7 minutes), because
in melee every unit loses men every second and 3 men were already enough. The cavalry got "attack" and
"back" alternately. Now:
- Losses count only from 15 % and at least 10 men since the last plan.
- At the enemy at least 10 s between two plans, routine at the latest after 20 s.
- Urgent reasons (own unit routs, enemy routs, new unit, STUCK) may trigger after only 4 s.
Run 22:30: "moved A1.8" (own cavalry on Claude's order) triggered many plans. Now only enemy movement counts.

2026-11-04 23:00 (owner rule): As long as nothing changes at the enemy, no new plan is needed. Repeated
cavalry attacks are done by the executor itself (cycle). So now only:
- urgent (after 4 s): enemy newly sighted, enemy routs, own unit routs, STUCK
- otherwise: enemy moves over 60 m, enemy loses 25 %, own unit loses 25 %
- safety plan after 60 s without a reason (instead of 12 to 30 s)
2026-11-04 run 23:09 (still with the old numbers): 26 plans in 6.5 minutes, of them 8 routine, 7 enemy losses,
5 enemy movement. So at the enemy now a 15 s minimum gap for normal reasons and enemy losses only from 25 %.
"Enemy sighted" counts only if the enemy was out of sight for 30 s (forest edge, flickering visibility).
"""

from twai_exec import alive, centroid, dist, own_units, pos, visible_foes

KIND_LABEL = {"inf": "Infantry", "ranged": "Ranged", "cav": "Cavalry", "other": "Other", "ship": "Ship"}

PLAN_EVERY = 8
PLAN_EVERY_CLOSE = 15   # at the enemy: minimum seconds between two plans (normal reasons)
URGENT_GAP = 4          # urgent reasons may trigger after this many seconds
CLOSE_M = 200.0
PLAN_MAX_WAIT = 60
PLAN_MAX_WAIT_CLOSE = 60
LOSS_MEN, LOSS_SHARE = 10, 0.25   # enemy losses since the last plan from which to replan
OWN_LOSS_SHARE = 0.25             # own losses since the last plan from which to replan
SIGHT_GAP = 30                    # "enemy sighted" only if it was out of sight this long
MOVED_M = 60.0
FIRE_LOSS = 5          # this many men lost under fire since the last tick -> replan at once
FIRE_COOLDOWN = 20
RECENT_S = 10          # window for "recent losses"
MELEE_M = 20.0         # this close to an enemy a unit counts as in melee (estimate)


def r5(v):
    return int(round(v / 5.0) * 5)


def xy(p):
    return "(%d,%d)" % (r5(p[0]), r5(p[1]))


class Reporter:
    def __init__(self):
        self.start_men = {}   # id -> men when first seen
        self.last_seen = {}   # enemy id -> unit (copy) and tick
        self.hist = {}        # id -> [(tick, men), ...] of the last RECENT_S seconds

    def observe(self, st):
        for u in st["units"]:
            if u["id"] not in self.start_men and u["men"] > 0:
                self.start_men[u["id"]] = u["men"]
            if u["side"] == "E" and u["visible"] is not False and u["men"] > 0:
                self.last_seen[u["id"]] = (dict(u), st["tick"])
            h = self.hist.setdefault(u["id"], [])
            if not h or h[-1][0] != st["tick"]:
                h.append((st["tick"], u["men"]))
            while h and h[0][0] < st["tick"] - RECENT_S:
                h.pop(0)

    def recent(self, u):
        """Losses in the last RECENT_S seconds as text, empty if none."""
        h = self.hist.get(u["id"])
        if not h:
            return ""
        lost = h[0][1] - u["men"]
        return "-%d men in %d s" % (lost, RECENT_S) if lost > 0 else ""

    @staticmethod
    def melee_with(u, others):
        close = [o for o in others if dist(pos(u), pos(o)) < MELEE_M]
        return "melee with " + "+".join(o["id"] for o in close) if close else ""

    def losses(self, u):
        s = self.start_men.get(u["id"])
        if not s:
            return ""
        lost = s - u["men"]
        return " (-%d%%)" % round(100.0 * lost / s) if lost > 0 else ""

    def text(self, st, ex=None):
        self.observe(st)
        mine = [u for u in own_units(st) if u["kind"] != "ship"]
        foes = visible_foes(st)
        foe_ids = {e["id"] for e in foes}
        live_mine = [u for u in mine if alive(u)]
        out = []
        out.append("Battle time %d s." % st["tick"])
        if live_mine and foes:
            mc, fc = centroid(pos(u) for u in live_mine), centroid(pos(e) for e in foes)
            front = min(dist(pos(a), pos(e)) for a in live_mine for e in foes)
            out.append("Own centroid %s, visible enemy %s, distance %d m, shortest distance %d m."
                       % (xy(mc), xy(fc), r5(dist(mc, fc)), r5(front)))
        out.append("")
        out.append("OWN UNITS (id | kind | type | position | men | state | task)")
        for u in mine:
            flags = []
            if u["routing"]:
                flags.append("ROUTING")
            if u["men"] <= 0:
                flags.append("DESTROYED")
            if u["hidden"]:
                flags.append("hidden")
            if u["under_fire"]:
                flags.append("under fire")
            if u["kind"] == "ranged" and u["ammo"] is not None:
                flags.append("ammo %d" % u["ammo"])
            if u["moving"]:
                flags.append("moving")
            if ex is not None and u["id"] in ex.stuck:
                flags.append("STUCK")
            if alive(u):
                m = self.melee_with(u, foes)
                if m:
                    flags.append(m)
            r = self.recent(u)
            if r:
                flags.append(r)
            tags = []
            if u["general"]:
                tags.append("General")
            if u["spear"]:
                tags.append("Spear")
            if u["range"] and u["kind"] != "ranged" and u["range"] > 0:
                tags.append("Thrown weapon %d m" % u["range"])
            elif u["kind"] == "ranged" and u["range"]:
                tags.append("Range %d m" % u["range"])
            job = ""
            if ex is not None and u["id"] in ex.mem:
                job = "%s: %s" % (ex.mem[u["id"]]["group"]["name"], ex.status.get(u["id"], ""))
            out.append("%s | %s%s | %s | %s | %d%s | %s | %s" % (
                u["id"], KIND_LABEL.get(u["kind"], u["kind"]), (", " + ", ".join(tags)) if tags else "",
                u["type"], xy(pos(u)), u["men"], self.losses(u), ", ".join(flags) or "-", job or "-"))
        out.append("")
        out.append("VISIBLE ENEMIES (id | kind | type | position | men | state | nearest own unit)")
        if not foes:
            out.append("none")
        for e in sorted(foes, key=lambda e: e["id"]):
            flags = []
            if e["moving"]:
                flags.append("moving")
            if e["under_fire"]:
                flags.append("under fire")
            m = self.melee_with(e, live_mine)
            if m:
                flags.append(m)
            r = self.recent(e)
            if r:
                flags.append(r)
            near = min(live_mine, key=lambda a: dist(pos(a), pos(e))) if live_mine else None
            tags = ["Spear"] if e["spear"] else []
            if e["general"]:
                tags.append("General")
            out.append("%s | %s%s | %s | %s | %d%s | %s | %s" % (
                e["id"], KIND_LABEL.get(e["kind"], e["kind"]), (", " + ", ".join(tags)) if tags else "",
                e["type"], xy(pos(e)), e["men"], self.losses(e), ", ".join(flags) or "-",
                ("%s in %d m" % (near["id"], r5(dist(pos(near), pos(e))))) if near else "-"))
        gone = []
        for fid, (e, t) in sorted(self.last_seen.items()):
            cur = st["by_id"].get(fid)
            if fid in foe_ids or (cur is not None and (not alive(cur))):
                continue
            gone.append("%s | %s | %s | last seen %s %d s ago" % (fid, KIND_LABEL.get(e["kind"], e["kind"]), e["type"],
                                                                xy(pos(e)), st["tick"] - t))
        never = sum(1 for u in st["units"] if u["side"] == "E" and alive(u)
                    and u["id"] not in foe_ids and u["id"] not in self.last_seen)
        routed = sum(1 for u in st["units"] if u["side"] == "E" and not alive(u))
        if gone:
            out.append("")
            out.append("ENEMIES OUT OF SIGHT (last seen)")
            out.extend(gone)
        out.append("")
        out.append("Enemies never seen: %d. Routed or destroyed enemies: %d." % (never, routed))
        if ex is not None and ex.warnings:
            out.append("")
            out.append("NOTES ON THE LAST PLAN")
            out.extend("- " + w for w in ex.warnings)
        return "\n".join(out)


class ChangeWatch:
    """Decides whether Claude should write a new plan now."""

    def __init__(self):
        self.ref = None        # state at the last plan: id -> (x, z, men, routing, visible)
        self.ref_tick = None
        self.prev_men = {}
        self.last_fire = -999
        self.seen_tick = {}    # enemy id -> last tick in which it was visible

    def mark_planned(self, st):
        self.ref = {u["id"]: (u["x"], u["z"], u["men"], bool(u["routing"]), u["visible"] is not False)
                    for u in st["units"]}
        self.ref_tick = st["tick"]

    def due(self, st, ex=None):
        """Returns (yes/no, reasons)."""
        t = st["tick"]
        reasons = []
        mine = [u for u in own_units(st) if alive(u) and u["kind"] != "ship"]
        foes = visible_foes(st)
        fire = [u["id"] for u in mine if u["under_fire"]
                and self.prev_men.get(u["id"], u["men"]) - u["men"] >= FIRE_LOSS]
        self.prev_men = {u["id"]: u["men"] for u in st["units"]}
        last_seen = dict(self.seen_tick)
        for u in st["units"]:
            if u["side"] == "E" and u["visible"] is not False:
                self.seen_tick[u["id"]] = t
        if self.ref is None:
            return True, ["first plan"]
        if fire and t - self.last_fire >= FIRE_COOLDOWN:
            self.last_fire = t
            return True, ["fast losses under fire: " + ", ".join(fire)]
        close = any(dist(pos(a), pos(e)) < CLOSE_M for a in mine for e in foes)
        wait = t - self.ref_tick
        if wait < URGENT_GAP:
            return False, []
        urgent, normal, lost_ids = [], [], []
        for u in st["units"]:
            r = self.ref.get(u["id"])
            if r is None:
                if u["men"] > 0 and (u["side"] == "A" or u["visible"] is not False):
                    urgent.append("new unit " + u["id"])
                continue
            if u["side"] == "E" and u["visible"] is False:
                continue
            if u["side"] == "E" and not r[4] and u["men"] > 0 and not u["routing"]:
                if t - last_seen.get(u["id"], -999) > SIGHT_GAP:
                    urgent.append("enemy sighted " + u["id"])
                continue
            if u["routing"] and not r[3] and u["men"] > 0:
                urgent.append(("routing " if u["side"] == "A" else "enemy routing ") + u["id"])
                continue
            if u["routing"] or u["men"] <= 0:
                continue
            lost = r[2] - u["men"]
            share = LOSS_SHARE if u["side"] == "E" else OWN_LOSS_SHARE
            if lost >= LOSS_MEN and lost >= share * max(r[2], 1):
                lost_ids.append(u["id"])
            if u["side"] == "E" and dist((r[0], r[1]), pos(u)) > MOVED_M:
                normal.append("moved " + u["id"])   # own units move on Claude's order
        if lost_ids:
            normal.insert(0, "losses " + ", ".join(lost_ids))
        if ex is not None and ex.stuck:
            urgent.append("STUCK " + ", ".join(sorted(ex.stuck)))
        if wait < (PLAN_EVERY_CLOSE if close else PLAN_EVERY):
            normal = []
        reasons = urgent + normal
        if not reasons and wait >= (PLAN_MAX_WAIT_CLOSE if close else PLAN_MAX_WAIT):
            reasons.append("routine after %d s" % wait)
        if reasons and close:
            reasons.insert(0, "enemy within %d m" % CLOSE_M)
        return bool(reasons), reasons[:8]
