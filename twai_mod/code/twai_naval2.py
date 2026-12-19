"""twai_naval2.py - SEA (package SEA 2026-11-25, owner rules naval.2 to naval.7 of 2026-11-20): TWAI leads the own ships
in a sea battle. Before SEA the executor dropped every ship ("is a ship, stays with the game AI") and the game AI sailed it.

What the old sea packages found (Z18p probe, evaluated as Z18q on 08.11.): melee(true) + attack_unit = a ram run at charge
speed; melee(false) + attack_unit = shooting from about 100 m; "board_ship" is no valid ability name (a ship lying
alongside was boarded by the game itself); hull damage is not readable; Row Hard (hard_10/20/30) is accepted. The bridge
already carries every order SEA needs (o=ID,attack,EID,melee; o=ID,move,x,z,run,angle,width; o=ID,ability,KEY;
o=ID,release) for ships too: no Lua or pack change. Z18r/Z18s (ship damage rule in the bridge) became naval.8 (not now).

Rules:
  naval.2  always attack, as attacker and as defender (no posture rule, the timer does not change it).
  naval.3  ram first: every attack goes out with melee on (the ram run). There is no board order; boarding is the second
           step the game itself does when a rammed ship lies alongside. A ship that cannot ram closes in the same way.
  naval.4  missile and artillery ships ram too: the same attack, no stand-off fire.
  naval.5  bow to the enemy. While the fleet is together (each war ship has an own war ship within NEIGHBOUR_M, no contact,
           less than DIEK_MAX_S) a diekplous: each war ship sails past the side of its enemy in a lane beside it, beyond its
           bow line, then rams it from the side or the stern. Once it is chaotic (contact, fleet apart, DIEK_MAX_S) each ship
           rams what is in front of its bow (distance, angle off the bow, side or stern shown), turns its bow to an enemy
           that bears down on its side, and keeps its target with hysteresis.
  naval.6  transports (class shp_trn, or a land unit carried by a ship): to a known coast point when it gets there before
           every enemy war ship, else board (attack, melee on). A sea battle has no coast point in the state today.
  naval.7  the general's ship fights like all others.
Row Hard (the ship's row_hard ability in twai_ships_<SET>.json) about ROW_HARD_M before impact (the unsent note in
strategy_naval.md), not before its initial time, not during its active time plus recharge.

Gate: only in a sea battle (battle_kind "naval"; with an unknown battle type ships are at least half of all units, as the
bridge's check_naval). Sieges and settlements keep their harbour ship logic (Z13z11b; Z19 stays open there). Hook in
twai_general2.Commander.tick: in a sea battle the tick returns these lines only. No import of twai_tactics (no cycle).
Port mode (SEA fix 12.12., twai_seaport): a city or settlement battle (kind siege or settlement) in which both sides have
ships is active too, but the Commander then runs its normal tick for the land units and appends the lines of port_lines
(only the ships NV leads this tick: no landing job, or waiting in the LND1a queue while the fight is on). A holding
defender (twai_seaport) keeps its ships at the hold point and rams only enemy ships within PORT_HOLD_R of it.
ATT-SEA (18.12., Attila data): Attila's naval_units_to_unit_abilites_junctions is empty; the ship abilities sit on the
crew land unit (att_ramming_speed on ram and fire ships, refill_ammo on archer crews, douse_fire). SEA_CREW_ROW_ON: a ship
whose ships-file row has no Row Hard takes the crew's ship speed ability (a self ability whose first phase raises
stat_ship_move_speed) from the unit set's abilities json. SEA_SHOOT_ON: a ship that can neither ram nor board (Attila
light archer ships; Rome II has none) and has a missile crew shoots (attack in fire mode) instead of the ram run, and gets
no Row Hard. SEA_REFILL_ON: such a shooter with no ammunition left uses the crew's ammo refill ability (a phase that adds
stat_remaining_ammo) once per active plus recharge time. Log "SEA: ...".
"""
import json
import math
import os
import statistics

import twai_exec as X
import twai_unitset as US
import twai_navfire as NF    # NAV2: archer ships try fire arrows once (switch NF.NAV2_ON)
import twai_seaport as SPT    # SEA fix 12.12.: port mode (switch SPT.SEA_PORT_ON)

SEA_ON = True   # SEA switch (owner rules naval.2 to naval.7); False = ships stay with the game AI as before
SEA_CREW_ROW_ON = True   # ATT-SEA: Row Hard from the crew's ship speed ability when the ships file has none (Attila)
SEA_SHOOT_ON = True      # ATT-SEA: a ship without ram and boarding but with a missile crew shoots (fire mode), no ram run
SEA_REFILL_ON = True     # ATT-SEA: a shooter without ammunition uses the crew's ammo refill ability (Attila refill_ammo)

# TWAI tuning values (not mod values; the owner confirms them after his game test)
NEIGHBOUR_M = 150.0      # fleet together: every war ship has another own war ship this close
CONTACT_PAD_M = 10.0     # contact: ship centres closer than both radii plus this
PASS_PAD_M = 15.0        # diekplous lane: this far beside the enemy hull
PASS_BEYOND_M = 60.0     # ... the lane point lies this far beyond the enemy's centre along the attack axis
DIEK_MAX_S = 240         # the diekplous ends this long after the battle start (then: ram what is in front)
FRONT_DEG = 90.0         # an angle this far off the bow doubles the cost of a target
SIDE_BONUS = 0.3         # a side or stern shown to us makes a target up to this share cheaper
THREAT_M = 150.0         # an enemy within this distance whose bow points at us ...
THREAT_CONE_DEG = 20.0   # ... within this cone ...
FRONT_CONE_DEG = 45.0    # ... and that is not in our front cone: we turn our bow to it (attack it)
KEEP_K = 0.75            # a new target must cost less than this share of the current target
ROW_HARD_M = 50.0        # strategy_naval.md note: fast rowing from about 50 m before impact (gap between the hulls)
ATTACK_RESEND_S = 10     # the same attack goes out again after this long (orders expire; not every tick: ram run)
MOVE_RESEND_M = 20.0     # a lane point that moved this far goes out again ...
MOVE_MIN_S = 3           # ... at most this often
MOVE_RESEND_S = 10       # the same move goes out again after this long
ANGLE_RESEND_DEG = 20.0  # a facing that changed this much counts as a new move
SHIP_WIDTH_M = 10.0      # move width at least this (as twai_tactics.SIEGE_SHIP_WIDTH_M, sc_siege_of_carthage)
COAST_MARGIN_S = 10.0    # naval.6: the transport must reach the coast this much sooner than any enemy war ship
COAST_ARRIVE_M = 40.0    # ... there it goes to the game AI (release), which lands the troops
INTERCEPT_M = 100.0      # ... a coast run turns to boarding when an enemy war ship gets this close
FALLBACK_RADIUS_M = 15.0  # only without a ships file (no mod values at all)

_CACHE = {}


def load_ships(path):
    """twai_ships_<SET>.json (Z18d) -> {"ships": {type: row}, ...}; {} without the file. Cached by path and mtime."""
    if not path:
        return {}
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return {}
    if key not in _CACHE:
        try:
            with open(path, "r", encoding="utf-8") as f:
                _CACHE[key] = json.load(f)
        except (OSError, ValueError):
            _CACHE[key] = {}
    return _CACHE[key]


def ships_path(cmd):
    """The ships file of the unit data set the Commander plays with (db.set_name in twai_unitsets.json), else the set
    twai_unitset.choose picks."""
    name = getattr(getattr(cmd.tac, "db", None), "set_name", None)
    man, man_path = US.load_manifest(cmd.dir)
    sets = (man or {}).get("sets") or {}
    if name in sets:
        f = (sets[name].get("files") or {}).get("ships")
        if f:
            return os.path.join(os.path.dirname(man_path), f)
    return US.choose(cmd.dir).get("files", {}).get("ships")


from twai_unitq import alive_strict as alive


from twai_unitq import dist_xz as dist


def bearing(ax, az, bx, bz):
    """Game bearing from a to b (0 = +z, clockwise)."""
    return math.degrees(math.atan2(bx - ax, bz - az)) % 360.0


def adiff(a, b):
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


def active(cmd, st):
    """True in a sea battle with own ships afloat."""
    if not SEA_ON:
        return False
    ships = [u for u in st["units"] if u["kind"] == "ship" and u["men"] > 0]
    if not any(u["side"] == "A" for u in ships):
        return False
    kind = (getattr(cmd.tac, "battle", None) or {}).get("kind")
    if kind == "naval":
        return True
    if kind:
        return SPT.port_battle(cmd.tac, st)   # SEA fix 12.12.: a port battle with ships of both sides (else Z13z11b)
    return 2 * len(ships) >= len([u for u in st["units"] if u["men"] > 0])


def sea_of(cmd):
    """One Sea object per Commander (= per battle)."""
    sea = getattr(cmd, "sea", None)
    if sea is None:
        sea = Sea(load_ships(ships_path(cmd)), getattr(cmd.tac, "db", None), cmd.log)
        cmd.sea = sea
    return sea


def tick(cmd, st):
    """Order lines for the own ships (the Commander's hook)."""
    sea = sea_of(cmd)
    out = sea.step(st, getattr(cmd.tac, "hands_off", None) or set(), getattr(cmd, "sea_coast", None))
    if NF.NAV2_ON:   # NAV2: archer ships try fire arrows once (twai_navfire)
        out = out + NF.tick(cmd, st, sea)
    return out


def port(cmd, st):
    """True in a port battle (SEA fix 12.12.): the Commander runs its normal tick and adds port_lines."""
    return SPT.port_battle(cmd.tac, st)


def port_prepare(cmd, st):
    """Before the tactician: the port state (fight / weak / attacks / holds) for the landing code."""
    sea = sea_of(cmd)
    SPT.update(cmd.tac, st, sea.table_all, is_trn=lambda u: bool(sea.info(u).transport))   # LND1 fix 13.12.: rule B R2 needs the transports


def port_lines(cmd, st, out):
    """After the normal tick: `out` without any line for a ship NV leads, plus NV's lines for those ships."""
    tac, sea = cmd.tac, sea_of(cmd)
    led = SPT.led_ids(tac, st)
    out = [l for l in out if l[2:].split(",", 1)[0] not in led]
    sea.last = {k: v for k, v in sea.last.items() if k in led}   # a ship LND1 had comes back with a fresh order
    if not led:
        return out
    s = SPT.state(tac)
    hold = {"pt": s["hold"], "r": SPT.PORT_HOLD_R} if s["role"] == "defender" and s["mode"] == "holds" and s["hold"] and not s.get("rb2") else None   # rule B R2: attack
    lines = sea.step(st, getattr(tac, "hands_off", None) or set(), getattr(cmd, "sea_coast", None), port=True, hold=hold,
                     lead=led)
    if NF.NAV2_ON:
        lines = lines + NF.tick(cmd, st, sea, only=led)   # a ship not led now keeps its fire arrow try
    return out + lines


class Info:
    __slots__ = ("transport", "can_ram", "speed", "radius", "row", "crew_row", "shooter", "refill")

    def __init__(self, transport, can_ram, speed, radius, row, crew_row=None, shooter=False, refill=None):
        self.transport, self.can_ram, self.speed, self.radius, self.row = transport, can_ram, speed, radius, row
        self.crew_row = crew_row   # ATT-SEA: Row Hard from the crew's abilities (SEA only, not the LND1 landing row)
        self.shooter = shooter     # ATT-SEA: no ram, no boarding, a missile crew: attack in fire mode
        self.refill = refill       # ATT-SEA: {"ability", "active_s", "recharge_s"} of the crew's ammo refill, or None


def _phases(rec):
    return [p for p in (rec or {}).get("phases") or [] if isinstance(p, dict)]


def _stat(phase, stat, how):
    """The value of one stat effect of an ability phase, else None."""
    for e in phase.get("stats") or []:
        if isinstance(e, (list, tuple)) and len(e) >= 3 and e[0] == stat and e[1] == how:
            try:
                return float(e[2])
            except (TypeError, ValueError):
                return None
    return None


def crew_abilities(db, utype):
    """ATT-SEA: (Row Hard row, refill row) from the abilities of a ship's crew unit in the unit set (Attila: the ship
    abilities sit on the crew land unit). Row Hard = a non-passive ability whose first phase multiplies
    stat_ship_move_speed by more than 1 (the largest wins; Douse Fire 0.5 and Replenish Ammo 0.25 do not count); refill =
    an ability with a phase that adds stat_remaining_ammo. Rows carry the keys row_hard() reads; (None, None) without data."""
    try:
        d = (db.get(utype) or {}) if db is not None else {}
        path = getattr(db, "abil_path", None)
    except Exception:   # noqa
        return None, None
    keys = list(d.get("abilities") or []) + [k for k in d.get("active_abilities") or [] if k not in (d.get("abilities") or [])]
    table = load_ships(path) if keys and path else {}
    row, best, refill = None, 1.0, None
    for k in keys:
        rec = table.get(k)
        if not isinstance(rec, dict) or rec.get("passive"):
            continue
        ph = _phases(rec)
        times = {"ability": k, "active_s": rec.get("active_time"), "recharge_s": rec.get("recharge_time")}
        m = _stat(ph[0], "stat_ship_move_speed", "mult") if ph else None
        if m is not None and m > best:
            best = m
            row = dict(times, speed_mult=m, initial_s=0.0, source="crew")
        if refill is None and any((_stat(p, "stat_remaining_ammo", "add") or 0.0) > 0.0 for p in ph):
            refill = times
    return row, refill


class Sea:
    def __init__(self, table, db=None, log=print):
        self.table_all = table or {}   # the whole ships file (SEA fix 12.12.: twai_seaport reads `ramming`)
        self.table = (table or {}).get("ships") or {}
        self.db = db
        self.log = log
        rows = list(self.table.values())
        trn = [r for r in rows if r.get("class") == "shp_trn"]

        def med(rs, k, dflt):
            xs = [float(r[k]) for r in rs if r.get(k)]
            return statistics.median(xs) if xs else dflt
        self.fb_speed = med(rows, "speed", 0.0)
        self.fb_radius = med(rows, "radius", FALLBACK_RADIUS_M)
        self.trn_speed = med(trn, "speed", min((float(r["speed"]) for r in rows if r.get("speed")), default=0.0))
        self.trn_radius = med(trn, "radius", self.fb_radius)
        self.t0 = None
        self.chaos = False
        self.passed = set()
        self.axis = None       # (fleet centre, forward, right) of the diekplous
        self.lane = {}         # uid -> (enemy id, side +1 right / -1 left of the attack axis)
        self.target = {}       # uid -> enemy id it rams
        self.last = {}         # uid -> (order, tick) last sent
        self.row_used = {}     # uid -> tick of the last Row Hard
        self.refill_used = {}  # ATT-SEA: uid -> tick of the last ammo refill
        self.coast = {}        # uid -> ("coast", (x, z)) | ("board",)
        self.released = set()
        self.told = set()
        self._info = {}

    # --- unit data
    def info(self, u):
        t = u["type"]
        if t not in self._info:
            row = self.table.get(t)
            if row is not None:
                crew_row, refill = crew_abilities(self.db, t) if (SEA_CREW_ROW_ON or SEA_REFILL_ON) else (None, None)
                crew = row.get("crew") or {}
                shooter = bool(SEA_SHOOT_ON and row.get("class") != "shp_trn" and not row.get("can_ram", True)
                               and not row.get("can_board", True) and crew.get("missile"))
                i = Info(row.get("class") == "shp_trn", bool(row.get("can_ram", True)),
                         float(row.get("speed") or self.fb_speed), float(row.get("radius") or self.fb_radius),
                         (row.get("row_hard") or [None])[0],
                         crew_row=crew_row if SEA_CREW_ROW_ON and not row.get("row_hard") and not shooter else None,
                         shooter=shooter, refill=refill if SEA_REFILL_ON and shooter else None)
            else:
                role = None
                try:
                    role = (self.db.get(t) or {}).get("role") if self.db is not None else None
                except Exception:   # noqa
                    role = None
                if role and role != "ship":   # a land unit afloat: its transport
                    i = Info(True, False, self.trn_speed, self.trn_radius, None)
                else:
                    i = Info(False, True, self.fb_speed, self.fb_radius, None)
            self._info[t] = i
        return self._info[t]

    def gap(self, a, b):
        return dist(a, b) - self.info(a).radius - self.info(b).radius

    def say(self, key, text):
        if key not in self.told:
            self.told.add(key)
            self.log("SEA: " + text)

    # --- one tick
    def step(self, st, hands_off=(), coast=None, port=False, hold=None, lead=None):
        """port: SEA fix 12.12., a port battle (the land units are the tactician's; hands_off already holds every ship NV
        does not lead). lead: only these ships. hold: {"pt", "r"} a holding defender: ram only within r of pt, else sail to pt."""
        now = st["tick"]
        units = st["units"]
        own = [u for u in units if u["side"] == "A" and u["kind"] == "ship" and alive(u)
               and u["id"] not in hands_off and u["id"] not in self.released and (lead is None or u["id"] in lead)]
        foes_all = [u for u in units if u["side"] == "E" and u["kind"] == "ship" and alive(u)]
        foes = [e for e in foes_all if e.get("visible") is not False]
        if self.t0 is None:
            self.t0 = now
            war_n = sum(1 for u in own if not self.info(u).transport)
            self.log("%s: %s, TWAI leads %d own ships (%d war ships, %d transports) against %d enemy ships "
                     "(naval.2 always attack, naval.3 ram, naval.5 diekplous then ram what is in front)%s" % (
                         "SEA port" if port else "SEA", "port battle" if port else "sea battle",
                         len(own), war_n, len(own) - war_n, len(foes_all), "" if self.table else
                         "; no ships file: no Row Hard, speeds and radii unknown"))
        land = sorted(u["id"] for u in units if u["side"] == "A" and u["kind"] != "ship" and alive(u))
        if land and not port:
            self.say("land", "own land units %s stay with the game AI in the sea battle" % ", ".join(land))
        if not own:
            return []
        # ATT-SEA: shooters stand off, so they neither hold the fleet together nor get a diekplous lane
        war = [u for u in own if not self.info(u).transport and not self.info(u).shooter]
        self.phase(war, own, foes_all, now)
        fmap = {e["id"]: e for e in foes}
        extra = []
        lines = []
        spots = self.hold_spots(own, hold) if hold is not None else {}
        for u in sorted(own, key=lambda x: x["id"]):
            uid = u["id"]
            if hold is not None:
                o = self.hold_order(u, foes, foes_all, hold, spots[uid])
            elif self.info(u).transport:
                o = self.transport_order(u, foes, foes_all, coast)
            elif self.info(u).shooter:   # ATT-SEA (SEA_SHOOT_ON): no ram, no boarding: shoot, no diekplous lane
                o = self.ram_order(u, foes, foes_all)
            elif not self.chaos and uid not in self.passed and foes:
                o = self.diek_order(u, war, foes)
            else:
                o = self.ram_order(u, foes, foes_all)
            if o is not None and o[0] == "attack":
                extra += self.row_hard(u, fmap.get(o[1]), now)
            if self.info(u).shooter:   # ATT-SEA (SEA_REFILL_ON): a dry shooter refills, also in the port hold
                extra += self.refill(u, now)
            line = self.emit(u, o, now)
            if line:
                lines.append(line)
        return lines + extra

    def phase(self, war, own, foes_all, now):
        """naval.5: together at the start (diekplous), chaotic from the first contact, a fleet apart or DIEK_MAX_S on."""
        if self.chaos:
            return
        why = None
        for u in own:
            for e in foes_all:
                if self.gap(u, e) <= CONTACT_PAD_M:
                    why = "contact %s with %s" % (u["id"], e["id"])
                    break
            if why:
                break
        if why is None and len(war) > 1:
            for u in war:
                if min(dist(u, v) for v in war if v is not u) > NEIGHBOUR_M:
                    why = "fleet apart (%s has no own war ship within %.0f m)" % (u["id"], NEIGHBOUR_M)
                    break
        if why is None and now - self.t0 >= DIEK_MAX_S:
            why = "%d s since the start" % DIEK_MAX_S
        if why:
            self.chaos = True
            self.log("SEA: chaotic now (%s): every ship rams what is in front of its bow" % why)

    # --- naval.5 diekplous
    def axes(self, war, foes):
        ox = sum(u["x"] for u in war) / len(war)
        oz = sum(u["z"] for u in war) / len(war)
        ex = sum(e["x"] for e in foes) / len(foes)
        ez = sum(e["z"] for e in foes) / len(foes)
        n = math.hypot(ex - ox, ez - oz)
        fwd = ((ex - ox) / n, (ez - oz) / n) if n > 1e-6 else (0.0, 1.0)
        lat = (fwd[1], -fwd[0])   # right of the attack axis (bearing + 90)
        return (ox, oz), fwd, lat

    def assign(self, war, foes, o, lat):
        """Own war ships and enemies both sorted across the attack axis; the i-th own ship takes the matching enemy and
        passes it on its own side (two ships on one enemy: one on each side)."""
        def across(u):
            return (u["x"] - o[0]) * lat[0] + (u["z"] - o[1]) * lat[1]
        ws = sorted(war, key=across)
        es = sorted(foes, key=across)
        n, m = len(ws), len(es)
        taken = set()
        self.lane = {}
        for i, u in enumerate(ws):
            if n > 1:
                e = es[int(round(i * (m - 1) / float(n - 1)))]
            else:
                e = min(es, key=lambda x: abs(across(x) - across(u)))
            side = 1 if across(u) >= across(e) else -1
            if (e["id"], side) in taken and (e["id"], -side) not in taken:
                side = -side
            taken.add((e["id"], side))
            self.lane[u["id"]] = (e["id"], side)
            self.log("SEA: diekplous: %s passes %s on its %s, then rams it from the side" % (
                u["id"], e["id"], "right" if side > 0 else "left"))

    def diek_order(self, u, war, foes):
        if self.axis is None:   # the attack axis is fixed once (fleet centre to enemy centre at the first lane plan)
            self.axis = self.axes(war, foes)
        o, fwd, lat = self.axis
        by = {e["id"]: e for e in foes}
        ln = self.lane.get(u["id"])
        if ln is None or ln[0] not in by:
            self.assign(war, foes, o, lat)
            ln = self.lane.get(u["id"])
        e = by[ln[0]]
        along = (u["x"] - e["x"]) * fwd[0] + (u["z"] - e["z"]) * fwd[1]
        if along >= self.info(e).radius:   # past the enemy's centre line: turn in and ram it
            self.passed.add(u["id"])
            self.target[u["id"]] = e["id"]
            self.log("SEA: %s passed %s, turns and rams it" % (u["id"], e["id"]))
            return ("attack", e["id"])
        off = ln[1] * (self.info(e).radius + self.info(u).radius + PASS_PAD_M)
        x = e["x"] + lat[0] * off + fwd[0] * PASS_BEYOND_M
        z = e["z"] + lat[1] * off + fwd[1] * PASS_BEYOND_M
        return ("move", x, z, math.degrees(math.atan2(fwd[0], fwd[1])) % 360.0)

    # --- SEA port, defender holds
    def hold_spots(self, own, hold):
        """Each ship its own spot around the hold point (SPT.PORT_HOLD_SPREAD_M apart, on a ring)."""
        out = {}
        for i, u in enumerate(sorted(own, key=lambda x: x["id"])):
            a = 2.0 * math.pi * i / max(1, len(own))
            r = SPT.PORT_HOLD_SPREAD_M if len(own) > 1 else 0.0
            out[u["id"]] = (hold["pt"][0] + r * math.sin(a), hold["pt"][1] + r * math.cos(a))
        return out

    def hold_order(self, u, foes, foes_all, hold, spot):
        """A holding ship rams an enemy ship within hold r of the hold point (not a transport), else keeps its spot, its
        bow to the known enemy ships."""
        near = [e for e in foes if math.hypot(e["x"] - hold["pt"][0], e["z"] - hold["pt"][1]) <= hold["r"]]
        if near and not self.info(u).transport:
            return self.ram_order(u, near, near)
        self.target.pop(u["id"], None)
        if math.hypot(u["x"] - spot[0], u["z"] - spot[1]) <= SHIP_WIDTH_M:
            return None
        ang = u.get("bearing") or 0.0
        if foes_all:
            ang = bearing(spot[0], spot[1], sum(e["x"] for e in foes_all) / len(foes_all),
                          sum(e["z"] for e in foes_all) / len(foes_all))
        return ("move", spot[0], spot[1], ang)

    # --- naval.3/4/5/7 ram what is in front
    def cost(self, u, e):
        d = dist(u, e)
        off = adiff(u["bearing"], bearing(u["x"], u["z"], e["x"], e["z"])) if u.get("bearing") is not None else 0.0
        if e.get("bearing") is not None:
            aspect = adiff(e["bearing"], bearing(e["x"], e["z"], u["x"], u["z"]))   # 0 = its bow points at us
            shown = 1.0 if aspect >= 90.0 else math.sin(math.radians(aspect))
        else:
            shown = 0.0
        return d * (1.0 + off / FRONT_DEG) * (1.0 - SIDE_BONUS * shown)

    def threat(self, u, foes):
        """An enemy close by whose bow points at us while it is not in our front: we turn our bow to it."""
        best = None
        for e in foes:
            d = dist(u, e)
            if d > THREAT_M or e.get("bearing") is None:
                continue
            if adiff(e["bearing"], bearing(e["x"], e["z"], u["x"], u["z"])) > THREAT_CONE_DEG:
                continue
            if u.get("bearing") is not None and adiff(u["bearing"], bearing(u["x"], u["z"], e["x"], e["z"])) \
                    <= FRONT_CONE_DEG:
                continue
            if best is None or d < best[0]:
                best = (d, e)
        return best[1] if best else None

    def ram_order(self, u, foes, foes_all):
        uid = u["id"]
        if not foes:
            if not foes_all:
                return None
            cx = sum(e["x"] for e in foes_all) / len(foes_all)
            cz = sum(e["z"] for e in foes_all) / len(foes_all)
            return ("move", cx, cz, bearing(u["x"], u["z"], cx, cz))
        by = {e["id"]: e for e in foes}
        cur = by.get(self.target.get(uid))
        th = self.threat(u, foes)
        if th is not None:
            best, why = th, "bow to %s, whose bow points at it" % th["id"]
        else:
            best = min(foes, key=lambda e: (self.cost(u, e), e["id"]))
            why = "in front"
            if cur is not None and not self.cost(u, best) < KEEP_K * self.cost(u, cur):
                best = cur
        shoot = self.info(u).shooter
        if best["id"] != self.target.get(uid):
            self.log("SEA: %s %s %s (%s, %.0f m)" % (uid, "shoots at" if shoot else "rams", best["id"], why, dist(u, best)))
        self.target[uid] = best["id"]
        return ("attack", best["id"], "fire") if shoot else ("attack", best["id"])

    def row_hard(self, u, e, now):
        """Row Hard about ROW_HARD_M before impact, with the ship's own times from the ships file."""
        r = self.info(u).row or self.info(u).crew_row   # ATT-SEA: the crew's ship speed ability (Attila ram speed)
        if self.info(u).shooter or not r or not r.get("ability") or e is None or self.gap(u, e) > ROW_HARD_M:
            return []
        if now - self.t0 < float(r.get("initial_s") or 0):
            return []
        last = self.row_used.get(u["id"])
        if last is not None and now - last < float(r.get("active_s") or 0) + float(r.get("recharge_s") or 0):
            return []
        self.row_used[u["id"]] = now
        self.log("SEA: %s Row Hard %s (%s %.0f m ahead)" % (u["id"], r["ability"], e["id"], self.gap(u, e)))
        return ["o=%s,ability,%s" % (u["id"], r["ability"])]

    def refill(self, u, now):
        """ATT-SEA (SEA_REFILL_ON): a shooter with no ammunition left uses its crew's ammo refill ability, at most once per
        active plus recharge time (the game slows the ship meanwhile)."""
        r = self.info(u).refill
        if not r or u.get("ammo") is None or u["ammo"] > 0:
            return []
        last = self.refill_used.get(u["id"])
        if last is not None and now - last < float(r.get("active_s") or 0) + float(r.get("recharge_s") or 0):
            return []
        self.refill_used[u["id"]] = now
        self.log("SEA: %s out of ammunition: %s" % (u["id"], r["ability"]))
        return ["o=%s,ability,%s" % (u["id"], r["ability"])]

    # --- naval.6 transports
    def transport_order(self, u, foes, foes_all, coast):
        uid = u["id"]
        enemy_war = [e for e in foes_all if not self.info(e).transport]
        plan = self.coast.get(uid)
        if plan is None:
            plan = ("board",)
            c = min(coast, key=lambda p: math.hypot(p[0] - u["x"], p[1] - u["z"])) if coast else None
            if c is not None and self.info(u).speed > 0:
                t_own = math.hypot(c[0] - u["x"], c[1] - u["z"]) / self.info(u).speed
                t_foe = min((math.hypot(c[0] - e["x"], c[1] - e["z"]) / self.info(e).speed for e in enemy_war
                             if self.info(e).speed > 0), default=float("inf"))
                if t_own + COAST_MARGIN_S < t_foe:
                    plan = ("coast", (float(c[0]), float(c[1])))
                self.log("SEA: transport %s: coast (%.0f, %.0f) in %.0f s, the first enemy war ship in %s s: %s" % (
                    uid, c[0], c[1], t_own, "%.0f" % t_foe if t_foe < float("inf") else "never",
                    "sails there" if plan[0] == "coast" else "too slow, boards instead"))
            else:
                self.log("SEA: transport %s: no coast point known, boards the nearest enemy (naval.6)" % uid)
            self.coast[uid] = plan
        if plan[0] == "coast":
            near = [e for e in enemy_war if dist(u, e) <= INTERCEPT_M]
            c = plan[1]
            if near:
                self.coast[uid] = plan = ("board",)
                self.log("SEA: transport %s: %s cuts it off from the coast, boards instead" % (uid, near[0]["id"]))
            elif math.hypot(c[0] - u["x"], c[1] - u["z"]) <= COAST_ARRIVE_M:
                self.log("SEA: transport %s at the coast, to the game AI (it lands the troops)" % uid)
                return ("release",)
            else:
                return ("move", c[0], c[1], bearing(u["x"], u["z"], c[0], c[1]))
        if not foes:
            return self.ram_order(u, foes, foes_all)
        e = min(foes, key=lambda x: (dist(u, x), x["id"]))
        if e["id"] != self.target.get(uid):
            self.log("SEA: transport %s boards %s (%.0f m)" % (uid, e["id"], dist(u, e)))
        self.target[uid] = e["id"]
        return ("attack", e["id"])

    # --- lines
    def emit(self, u, o, now):
        """One line when the order changed or is due again; None otherwise."""
        if o is None:
            return None
        uid = u["id"]
        last = self.last.get(uid)
        lo, lt = last if last else (None, None)
        if o[0] == "attack":
            due = lo is None or lo[0] != "attack" or tuple(lo[1:]) != tuple(o[1:]) or now - lt >= ATTACK_RESEND_S
            # naval.3/4: melee on = the ram run, also for missile ships; ATT-SEA: a shooter's order carries "fire"
            line = X.fmt(uid, ("attack", o[1], o[2] if len(o) > 2 else "melee"))
        elif o[0] == "move":
            if lo is None or lo[0] != "move":
                due = True
            else:
                moved = math.hypot(o[1] - lo[1], o[2] - lo[2]) > MOVE_RESEND_M or adiff(o[3], lo[3]) > ANGLE_RESEND_DEG
                due = (moved and now - lt >= MOVE_MIN_S) or now - lt >= MOVE_RESEND_S
            line = X.fmt(uid, ("move", o[1], o[2], "run", o[3], max(float(u.get("width") or 0.0), SHIP_WIDTH_M)))
        elif o[0] == "release":
            self.released.add(uid)
            due = True
            line = X.fmt(uid, ("release",))
        else:
            return None
        if not due:
            return None
        self.last[uid] = (o, now)
        return line
