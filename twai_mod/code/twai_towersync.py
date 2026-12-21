"""twai_towersync.py - TS1 (owner 21.12., game test 20261221_154232): towers and ladders set off together, and one that runs
ahead waits, except in reach of enemy artillery or bows.

Cause: vehicles 1 and 4 (own melee crews) went to the wall at the assault start while vehicles 2 and 3 were still being
taken over after MSC1 (their missile crews dropped them); they arrived alone. There was no rule that holds a tower for the
others. Owner: "die anderen Türme bzw. Leitern sollen noch warten bis die anderen abfahrbereit sind statt vorauszufahren";
a tower ahead may wait, "das soll nicht passieren sobald er in Reichweite von Artillerie und Katapulten oder
Bogenschützen kommt. Bei allen anderen Fernkämpfern bzw. Beschuss von Türmen darf er warten."

TS1, siege attack, wall vehicles only (tower, ladder, engine; no ram, no gallery), not docked:
1. Together: a wall job does not start (no assault order, no hand-over to the game AI, LG1) until every live wall vehicle
   has a melee crew (twai_misscrew.melee; a missile crew that has to drop its vehicle is no crew), at most TS1_MAX_S after
   the first held tick. The held carrier keeps its vehicle by a pure halt (Z13z6: no march order for engines).
2. Ahead: a carrier TWAI drives (not with the game AI: taking it back and forth broke the game AI on 21.12.) that is
   TS1_AHEAD_M nearer its wall piece than the slowest wall vehicle halts until the gap is below TS1_RESUME_M, at most
   TS1_AHEAD_MAX_S. A vehicle that did not move TS1_MOVE_M in TS1_STUCK_S (stuck or lost, SE1 handles it) is no slowest one
   to wait for and is never held (game test SE1 scene: a stuck tower 58 m before the wall).
3. Danger: a waiting vehicle in reach of enemy artillery or a bow unit (a missile "arrow" unit that is no crossbow) goes
   on at once; crossbows, slings, javelins and the wall towers do not stop a wait.
While a job is held its no-move timers start again (twai_siege would drop it as "no siege equipment").
Switch TS1_ON. State sa._ts1. Log "TS1:". Hooks in twai_siege (step before update_vehicles, _carrier_group). Never raises.
"""
import math

TS1_ON = True
TS1_MAX_S = 120          # guessed: the longest wait for the other crews
TS1_AHEAD_M = 40.0       # guessed: this much nearer the wall than the slowest wall vehicle: it waits
TS1_RESUME_M = 15.0      # ... until the gap is below this
TS1_MARGIN_M = 15.0      # as STS1_MARGIN_M: reach of a shooter plus this
TS1_STUCK_S = 20         # guessed: a vehicle that moved less than TS1_MOVE_M in this long is stuck or lost (SE1 decides):
TS1_MOVE_M = 3.0         # ... it is not the slowest one to wait for, and it is not held (it does not run ahead)
TS1_FIRST_S = 5        # XB1 21.12.: a carrier waits this long for the vehicle list at the start
TS1_AHEAD_MAX_S = 60     # guessed: the longest wait of one tower ahead, then it goes on for good
LBL = "TS1: "
_WALL = ("tower", "ladder", "engine")
_XBOW = ("crossbow", "armbrust", "arbalest", "balestr", "xbow")


def _p(o):
    return (o["x"], o["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def mem(sa):
    m = sa.__dict__.get("_ts1")
    if m is None:
        m = sa.__dict__["_ts1"] = {"now": 0, "t0": None, "go": False, "ready": {}, "wait": {}, "danger": {}, "said": set(),
                                   "dist": {}, "mv": {}, "done": set()}
    return m


def _say(sa, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        sa.tac.log(LBL + text)


def bow_or_artillery(tac, e):
    """True for an enemy artillery unit or a bow unit (missile type arrow, no crossbow by its key or name)."""
    try:
        if tac.foe_role(e) == "artillery":
            return True
    except Exception:  # noqa
        pass
    try:
        row = tac.db.get(e.get("type") or e.get("key") or "") or {}
    except Exception:  # noqa
        row = {}
    mis = row.get("missile") or {}
    if mis.get("type") not in ("arrow", "bow"):
        return False
    name = ("%s %s %s" % (e.get("type") or "", row.get("land_unit") or "", row.get("name") or "")).lower()
    return not any(w in name for w in _XBOW)


def danger(sa, p, foes):
    """The enemy artillery or bow unit that reaches p (its range plus TS1_MARGIN_M), or None."""
    try:
        from twai_unitq import enemy_range
        for e in foes or ():
            if e.get("routing") or e.get("visible") is False or e.get("ammo") == 0:
                continue
            r = enemy_range(sa.tac, e)
            if r > 0 and _d(p, _p(e)) <= r + TS1_MARGIN_M and bow_or_artillery(sa.tac, e):
                return e
    except Exception:  # noqa
        return None
    return None


def _wall_vehicles(sa, st):
    veh = st.get("vehicles") or {}
    c = getattr(sa.tac, "city", None)
    out = {}
    for i, v in veh.items():
        if sa.veh_kind.get(i) not in _WALL:
            continue
        crew = sa.veh_crew.get(i)
        j = sa.jobs.get(crew) or (getattr(sa, "veh_job", None) or {}).get(i)
        if j is not None and (j.get("docked") or j.get("k") in (getattr(sa, "docked", None) or {})):
            continue
        try:
            if c is not None and c.is_inside(v["x"], v["z"]) is True:
                continue
        except Exception:  # noqa
            pass
        out[i] = (v, crew, j)
    return out


def step(sa, st, foes=()):
    """Once per siege step: readiness, the slowest vehicle, the danger per vehicle, timers of held jobs. Never raises."""
    if not TS1_ON:
        return
    try:
        import twai_misscrew as MC
        m = mem(sa)
        now = m["now"] = st["tick"]
        m["veh"] = m.get("veh") or bool(st.get("vehicles"))   # XB1b: the map has siege vehicles (sticky: v= every 5 ticks)
        if sa.phase not in ("assault", "breach") or sa.open_gates:
            return
        tac = sa.tac
        own = {u["id"]: u for u in tac.own(st)}
        wv = _wall_vehicles(sa, st)
        ready = {i: bool(crew and own.get(crew) and MC.melee(tac, own[crew])) for i, (v, crew, j) in wv.items()}
        m["ready"] = ready
        m["danger"] = {i: danger(sa, _p(v), foes) for i, (v, crew, j) in wv.items()}
        m["dist"] = {i: _d(_p(v), tuple(j["pos"])) for i, (v, crew, j) in wv.items() if j and j.get("pos")}
        for i, (v, crew, j) in wv.items():   # last move of each vehicle
            r = m["mv"].get(i)
            if r is None or _d(_p(v), r[0]) >= TS1_MOVE_M:
                m["mv"][i] = (_p(v), now)
        if not m["go"] and wv:
            if m["t0"] is None:
                m["t0"] = now
            if all(ready.values()):
                m["go"] = True
                tac.log(LBL + "all %d towers and ladders have a melee crew: they set off together" % len(wv))
            elif now - m["t0"] >= TS1_MAX_S:
                m["go"] = True
                tac.log(LBL + "waited %d s for the crews of vehicle %s: the others set off" % (
                    TS1_MAX_S, ", ".join(str(i) for i, r in sorted(ready.items()) if not r)))
        for uid, j in sa.jobs.items():   # a held job: its no-move timers start again
            if j.get("ts1") and own.get(uid) and j.get("pos"):
                j["since"], j["start_d"] = now, _d(_p(own[uid]), tuple(j["pos"]))
                j.pop("ts1")
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r, no wait" % (ex,))
        except Exception:  # noqa
            pass


def hold(sa, j, u, add):
    """_carrier_group: True when the wall job j of u waits now (a pure halt keeps its vehicle). Never raises."""
    if not TS1_ON or j.get("what") != "wall piece" or j.get("game") or j.get("gallery") or j.get("docked"):
        return False
    try:
        m = mem(sa)
        i = next((k for k, c in sa.veh_crew.items() if c == u["id"]), None)
        kind = (getattr(sa, "kinds", None) or {}).get(u["id"])
        t0 = getattr(sa, "phase_t", None)
        if i is None and not m["go"] and (kind == "tower" or (m.get("veh") and kind in _WALL)) and (
                t0 is None or m["now"] - t0 < TS1_FIRST_S):
            # XB1c (session 20261221_171647): _carrier_group runs before step() and update_vehicles in a tick, so in the
            # first tick of the assault m["now"] is 0 and the v= lines may be missing: a tower always waits, counted from
            # the start of the phase (phase_t)
            # XB1 21.12. (session 20261221_162317): in the first tick the crews are not known yet, LG1 handed both
            # towers to the game AI at once and TS1 could never hold them (no timer reset for these few seconds)
            add({"name": "Carrier %s" % u["id"], "units": [u["id"]], "task": "halt", "pure": True},
                "waits for the vehicle list (TS1)")
            return True
        if i is None or sa.veh_kind.get(i) not in _WALL:
            return False
        e = m["danger"].get(i)
        why = None
        if not m["go"]:
            why = "waits for the crews of the other towers and ladders"
        elif i not in m["done"]:
            stuck = lambda k: m["now"] - (m["mv"].get(k) or (None, m["now"]))[1] >= TS1_STUCK_S   # noqa: E731
            ds = [d for k, d in m["dist"].items() if k != i and (k in m["wait"] or not stuck(k))]
            me = m["dist"].get(i)
            w = m["wait"].get(i)
            if me is not None and ds and (w is not None or not stuck(i)):
                gap = max(ds) - me
                if w is not None and m["now"] - w >= TS1_AHEAD_MAX_S:
                    m["wait"].pop(i, None)
                    m["done"].add(i)
                    sa.tac.log(LBL + "%s waited %d s ahead of the others: it goes on" % (u["id"], TS1_AHEAD_MAX_S))
                elif w is not None or gap >= TS1_AHEAD_M:
                    if gap < TS1_RESUME_M:
                        m["wait"].pop(i, None)
                        sa.tac.log(LBL + "%s goes on, the others are near (%.0f m)" % (u["id"], gap))
                    else:
                        if w is None:
                            m["wait"][i] = m["now"]
                            sa.tac.log(LBL + "%s is %.0f m ahead of the slowest tower: it waits" % (u["id"], gap))
                        why = "waits %.0f m ahead of the others" % gap
        if why is None:
            return False
        if e is not None:
            _say(sa, m, ("danger", i, e.get("id")), "%s (vehicle %d) is in reach of %s (artillery or bows): it does not wait" % (
                u["id"], i, e.get("id")))
            m["wait"].pop(i, None)
            return False
        j["ts1"] = True
        add({"name": "Carrier %s" % u["id"], "units": [u["id"]], "task": "halt", "pure": True}, "%s (TS1)" % why)
        return True
    except Exception:  # noqa
        return False
