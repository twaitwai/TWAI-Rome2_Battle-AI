"""twai_proxyfight.py - test tool (critic round 1, 07.12.): the CitySim proxy fight of test_twai_cty1b (houses and
walls ignored; ranged units stand and shoot in range; the executor's keep_range retreat is modelled) plus a per-unit
order churn meter: changes of (group, task, target or point +-15 m) and owners (twai_arbiter.owner_of) in 10 s windows.
Used by test_twai_vil4f and the critic fix checks. No game, no files written."""
import sys, os, math, json
import _twaipath  # noqa
import twai_paths as P
import twai_tactics as T
import twai_arbiter as ARB

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")


def un(uid, typ, x, z, men=None, kind=None, vis=True):
    d = DB.get(typ) or {}
    if kind is None:
        r = DB.role_of({"type": typ})
        kind = "cav" if T.is_cav(r) or r == "general" else ("ranged" if r in ("missile", "archer", "slinger", "javelin", "missile_inf") else "inf")
    ammo = 100 if kind == "ranged" else None
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z),
            "men": int(men if men is not None else (d.get("men") or 150)), "routing": False, "moving": False,
            "ctl": True, "hidden": False, "visible": vis, "under_fire": False, "ammo": ammo, "range": 0, "width": 20.0,
            "idle": False, "alt": 2.3, "bearing": 0.0, "general": uid.endswith(".1"), "gen_set": True, "spear": False}


def mkst(units, tick, phase="battle"):
    st = {"tick": tick, "phase": phase, "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


class CitySim:
    MELEE_M, K, ROUT = 12.0, 0.01, 0.35

    def __init__(self, units, plan, home=(0.0, 0.0), ehome=(0.0, -600.0)):
        self.u = {x["id"]: dict(x) for x in units}
        self.start = {k: v["men"] for k, v in self.u.items()}
        self.loss = {k: 0.0 for k in self.u}
        self.plan, self.order = plan, {}
        self.home, self.ehome = home, ehome
        self.track = {k: [] for k in self.u}

    def apply(self, groups):
        for g in groups or []:
            for uid in g.get("units") or []:
                if uid not in self.u:
                    continue
                if g.get("task") == "attack" and g.get("target") in self.u:
                    self.order[uid] = ("attack", g["target"], g.get("engage_within_m"), g.get("keep_range_m"))
                elif g.get("task") == "move":
                    p = next((q for q in g.get("positions") or [] if q.get("unit") == uid), None)
                    to = (p["x"], p["z"]) if p else tuple(g.get("to") or (self.u[uid]["x"], self.u[uid]["z"]))
                    self.order[uid] = ("move", to, g.get("engage_within_m"))
                else:
                    self.order[uid] = ("halt", None, g.get("engage_within_m"))

    @staticmethod
    def d(a, b):
        return math.hypot(a["x"] - b["x"], a["z"] - b["z"])

    def fit(self, u):
        return u["men"] > 0 and not u["routing"]

    def near(self, u, r):
        es = [e for e in self.u.values() if e["side"] != u["side"] and self.fit(e) and self.d(u, e) <= r]
        return min(es, key=lambda e: (self.d(u, e), e["id"])) if es else None

    def go(self, u, p, run=True):
        dx, dz = p[0] - u["x"], p[1] - u["z"]
        L = math.hypot(dx, dz)
        d = DB.get(u["type"]) or {}
        v = (d.get("speed_run") or 3.0) if run else (d.get("speed_walk") or 1.5)
        if L > 0.5:
            k = min(1.0, v / L)
            u["x"], u["z"] = u["x"] + dx * k, u["z"] + dz * k
            u["bearing"] = math.degrees(math.atan2(dx, dz)) % 360.0
            u["moving"] = True

    def step(self, t):
        for u in self.u.values():
            u["moving"] = False
        for u in self.u.values():
            if not self.fit(u):
                if u["men"] > 0 and u["routing"]:
                    self.go(u, self.home if u["side"] == "A" else self.ehome)
                continue
            if self.near(u, self.MELEE_M):
                continue
            if u["side"] == "E":
                e = self.near(u, 30.0)
                kind, arg = self.plan.get(u["id"], ("hold", None))
                if e is not None and kind != "still":
                    self.go(u, (e["x"], e["z"]))
                elif kind == "push" or (kind == "wait" and t >= arg[1]):
                    self.go(u, arg if kind == "push" else arg[0], run=False)
                elif kind == "path":   # arg: list of points, walk them in order
                    while arg and math.hypot(arg[0][0] - u["x"], arg[0][1] - u["z"]) < 3:
                        arg.pop(0)
                    if arg:
                        self.go(u, arg[0], run=False)
                continue
            o = self.order.get(u["id"], ("halt", None, None))
            e = self.near(u, o[2]) if o[2] else None
            if u["kind"] == "ranged" and o[0] == "attack" and self.fit(self.u[o[1]]):
                tg = self.u[o[1]]
                rng = float(((DB.get(u["type"]) or {}).get("missile") or {}).get("range") or 150.0)
                kr = o[3] if len(o) > 3 else None
                ne = self.near(u, kr) if kr else None
                if ne is not None:      # executor keep_range reflex: step away from the nearest enemy
                    self.go(u, (2 * u["x"] - ne["x"], 2 * u["z"] - ne["z"]))
                elif self.d(u, tg) > rng:
                    self.go(u, (tg["x"], tg["z"]))
                else:
                    self.shots = getattr(self, "shots", {})
                    self.shots[tg["id"]] = self.shots.get(tg["id"], 0.0) + self.K * 0.3 * u["men"]
                continue
            if o[0] == "attack" and self.fit(self.u[o[1]]):
                tg = self.u[o[1]]
                if self.d(u, tg) > self.MELEE_M - 2:
                    self.go(u, (tg["x"], tg["z"]))
            elif e is not None:
                self.go(u, (e["x"], e["z"]))
            elif o[0] == "move":
                self.go(u, o[1])
        hits = {}
        for u in self.u.values():
            if not self.fit(u):
                continue
            cs = [e for e in self.u.values() if e["side"] != u["side"] and self.fit(e) and self.d(u, e) <= self.MELEE_M]
            for e in cs:
                ne = len([x for x in self.u.values() if x["side"] == u["side"] and self.fit(x) and self.d(x, e) <= self.MELEE_M])
                a, b = DB.get(u["type"]) or {}, DB.get(e["type"]) or {}
                hits[e["id"]] = hits.get(e["id"], 0.0) + self.K * u["men"] / len(cs) * \
                    ((a.get("melee_attack") or 8) + 10.0) / ((b.get("melee_defence") or 8) + 10.0) * (1 + 0.25 * (ne - 1))
        for k, h in list(getattr(self, "shots", {}).items()):
            hits[k] = hits.get(k, 0.0) + h
        self.shots = {}
        for k, h in hits.items():
            u = self.u[k]
            self.loss[k] += h
            u["men"] = max(0, int(round(self.start[k] - self.loss[k])))
            if u["men"] < self.ROUT * self.start[k]:
                u["routing"] = True
        for k, u in self.u.items():
            self.track[k].append((round(u["x"], 1), round(u["z"], 1)))


def sig(g, uid):
    """order signature of a unit in a group: (owner, task, target or rounded point)."""
    name = g.get("name") or "?"
    task = g.get("task")
    if task == "attack":
        arg = g.get("target")
    elif task == "move":
        p = next((q for q in g.get("positions") or [] if q.get("unit") == uid), None)
        to = (p["x"], p["z"]) if p else tuple(g.get("to") or (0, 0))
        arg = (round(to[0]), round(to[1]))
    else:
        arg = None
    return (name, task, arg)


def owner(name):
    try:
        return ARB.owner_of(name)[0]
    except Exception:
        return name.split(" ")[0]


def record(tac, rec, t):
    seen = set()
    for g in tac.last_groups or []:
        for uid in g.get("units") or []:
            if uid in seen:
                continue
            seen.add(uid)
            rec.setdefault(uid, []).append((t, sig(g, uid)))


def churn(rec, win=10, move_m=15.0):
    """per unit: max distinct owners in a window, max order changes in a window, list of changes."""
    out = {}
    for uid, h in rec.items():
        ch = []
        prev = None
        for t, s in h:
            if prev is not None:
                same = prev[1] == s[1] and prev[0].split(" ")[:2] == s[0].split(" ")[:2]
                if same and s[1] == "move" and prev[2] and s[2]:
                    same = math.hypot(prev[2][0] - s[2][0], prev[2][1] - s[2][1]) < move_m
                elif same:
                    same = prev[2] == s[2]
                if not same:
                    ch.append((t, prev, s))
            prev = s
        mx_ch, mx_own = 0, 0
        for t, s in h:
            w = [x for x in ch if t <= x[0] < t + win]
            mx_ch = max(mx_ch, len(w))
            ws = {owner(x[1][0]) for x in h if t <= x[0] < t + win}
            mx_own = max(mx_own, len(ws))
        out[uid] = {"max_changes": mx_ch, "max_owners": mx_own, "changes": ch}
    return out


def show(an, top=8, detail=4, only=None):
    items = sorted(an.items(), key=lambda kv: (-kv[1]["max_changes"], -kv[1]["max_owners"], kv[0]))
    for uid, a in items[:top]:
        if only and uid not in only:
            continue
        print("  %s: max %d changes / 10 s, max %d owners / 10 s, %d changes total" % (
            uid, a["max_changes"], a["max_owners"], len(a["changes"])))
        for t, p, s in a["changes"][:detail]:
            print("     t%d %s -> %s" % (t, (p[0], p[1], p[2]), (s[0], s[1], s[2])))
