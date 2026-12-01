# -*- coding: utf-8 -*-
"""twai_artillery.py - Z24 (2026-11-07): ammunition choice for every missile unit, artillery in the field and in the
siege attack. Python only (the bridge 4f already takes o=ID,ammo,flaming,<shot type> for any shot type and
o=ID,ammo,normal,<shot type>; it keeps one on/off state per unit, so a switch between two special shot types goes
through normal first).

Ammunition (twai_ammo.json, DeI tables; Z24 added the 175 artillery types and 'proj' = projectile -> [range, minimum
range, damage, ap, bonus vs infantry, damages buildings]):
  * flaming: against siege equipment carriers (as Z13y), elephants, and for artillery against gates and towers
    (artillery_flammable). Not with twai_flaming_off.txt or twai_rain.txt (the bridge cannot read the weather).
  * heavy arrows (small_arm_heavy): target armour >= AMMO_HEAVY_ARMOUR and within the heavy range.
  * whistling arrows (severe morale hit): target in melee with own units.
  * poison arrows: enemy foot not yet in melee, within AMMO_POISON_LINE_M of own melee units.
  * artillery explosive pots (bonus vs infantry, area): packed foot (AMMO_PACK_MEN men or another enemy within
    AMMO_PACK_M), not in melee; without pots poison (carcass); otherwise the default stone or bolt.
Artillery in the field (role artillery, out of the missile groups): stands ART_BACK_M behind the first line, spread
ART_SPREAD_M; shoots the best target between its minimum range and ART_RANGE_K x range that has no own unit within
ART_FRIENDLY_M (artillery > elephants > missiles > packed and large foot > cavalry; moving targets less); keeps a target
ART_STICK_S unless a much better one appears; pulls back behind own foot when an enemy that nobody holds comes within
ART_SAFE_M (cavalry ART_CAV_SAFE_M). In the siege attack: gate first (as before), once a gate is open the towers that
cover the gate and the docking pieces, then packed enemies outside the walls.
Off switches in the game folder: twai_ammochoice_off.txt (only the Z13y flaming rule), twai_arty_off.txt (artillery as
an ordinary missile unit, as before Z24).
"""

import os
import re
import time

import twai_siege as SG
from twai_siege import dist, pos, norm

AMMO_OFF_MARKER = "twai_ammochoice_off.txt"
ARTY_OFF_MARKER = "twai_arty_off.txt"
RAIN_MARKER = "twai_rain.txt"

AMMO_GAP_S = SG.FLAME_GAP_S      # at least this long between two ammunition switches of one unit
AMMO_HEAVY_ARMOUR = 50           # heavy arrows against this much armour or more (Z18d: DeI scale, armour_ref)
AMMO_RANGE_K = 0.95              # a special projectile only when the target is within this share of its range
AMMO_PACK_M = 30.0               # packed: another enemy this close to the target
AMMO_PACK_MEN = 120              # ... or the target alone has this many men
AMMO_POISON_LINE_M = 120.0       # poison: the target is this close to own melee units (the clash is near)
AMMO_MELEE_M = 25.0              # in melee (as CONTACT of the tactician)

ART_BACK_M = 45.0                # artillery stands this far behind the centre of the first line
ART_SPREAD_M = 30.0              # ... this far apart
ART_SPOT_TOL_M = 30.0            # within this distance of its spot it stays where it is
ART_RANGE_K = 0.92               # targets up to this share of the range
ART_MIN_EXTRA_M = 5.0            # ... and this much beyond the minimum range
ART_FRIENDLY_M = 35.0            # no target with an own unit this close (artillery scatters)
ART_SAFE_M = 110.0               # an enemy nobody holds this close: the artillery pulls back
ART_CAV_SAFE_M = 160.0           # ... enemy cavalry this close
ART_HELD_M = 30.0                # an enemy with an own (non-artillery) unit this close is held
ART_SHELTER_M = 30.0             # pulls back to this far behind the nearest own foot unit (away from the threat)
ART_STICK_S = 12                 # keeps its target at least this long ...
ART_SWITCH_K = 1.3               # ... and afterwards unless a target scores this much better
ART_TOWER_COVER_M = 210.0        # siege attack: towers this close to the gate or a docking piece are targets
ART_BROKEN_HEALTH = 0.05         # building health (b= lines) at most this: destroyed

ROLE_SCORE = {"artillery": 100, "elephant": 85, "missile_inf": 70, "pike_inf": 65, "javelin_inf": 60,
              "spear_inf": 55, "melee_inf": 55, "special": 50, "chariot": 45, "general": 35, "missile_cav": 25,
              "shock_cav": 20, "melee_cav": 20}
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special", "missile_inf", "javelin_inf")
AMMO_RAM_NORMAL = True             # Z13z4 (owner G13w3): small arms shoot normal missiles at a ram, flaming at
                                    # ladders, towers and tortoises (artillery still burns everything)
ART_KEYS = {"flaming": "artillery_flammable", "explosive": "artillery_explosive", "poison": "artillery_poison"}
ARM_KEYS = {"flaming": "small_arm_flaming", "heavy": "small_arm_heavy", "whistling": "small_arm_whistling",
            "poison": "small_arm_poison"}
WORDS = {"flaming": "flaming", "heavy": "heavy arrows", "whistling": "whistling arrows", "poison": "poison",
         "explosive": "explosive pots"}


def marker(game_dir, name):
    return bool(game_dir) and os.path.exists(os.path.join(game_dir, name))


def ammo_enabled(game_dir):
    return not marker(game_dir, AMMO_OFF_MARKER)


def arty_enabled(game_dir):
    return not marker(game_dir, ARTY_OFF_MARKER)


def proj_table():
    """'proj' of twai_ammo.json: projectile -> [range, minimum range, damage, ap, bonus vs infantry, buildings]."""
    return SG.ammo_json().get("proj", {})   # Z18d: the mod set's table (SG.set_ammo_file), loaded once there


def is_art(tac, u, ent=None):
    ent = SG.ammo_table().get(u["type"]) if ent is None else ent
    return bool((ent or {}).get("art")) or tac.eff_role(u) == "artillery"


def shot_of(proj, kind, art):
    """Shot type key for the bridge: from the table, else by the kind of ammunition."""
    s = SG.shot_table().get(proj or "")
    if s:
        return s
    if kind is None:
        return "artillery_default" if art else "small_arm_default"
    return (ART_KEYS if art else ARM_KEYS).get(kind, "artillery_default" if art else "small_arm_default")


def ranges(tac, u):
    """(range, minimum range) of a unit: game value from the state, else the default projectile, else the unit data."""
    ent = SG.ammo_table().get(u["type"]) or {}
    p = proj_table().get(ent.get("d") or "")
    rng = u.get("range") or (p[0] if p else None) or (tac.db.get(u["type"]).get("missile") or {}).get("range") or 120
    mn = p[1] if p else 0
    return float(rng), float(mn or 0)


def proj_range(proj, unit_rng):
    p = proj_table().get(proj or "")
    return float(p[0]) if p and p[0] else unit_rng


class Ammo:
    """Chooses the ammunition of every own missile unit by its target (attack order, building, or what it shoots at
    will). One switch per unit and AMMO_GAP_S; from one special shot type to another through normal."""

    def __init__(self):
        self.cur = {}          # uid -> kind in use (None = default)
        self.t = {}
        self.seen = {}         # enemy id -> (tick last seen as a carrier, info), as SG.Flaming
        self.bad = set()       # units the bridge refused a shot type for (the bridge then refuses every special one)
        self.off = False       # the bridge switched ammo off for the battle
        self.told = set()

    # --- log learning (commander reads twai_log.txt)
    def report(self, unit, shot, why):
        if unit == "*":
            if not self.off:
                self.off = True
            return
        if unit not in self.bad:
            self.bad.add(unit)
            self.cur.pop(unit, None)

    def flaming_ok(self, tac):
        return SG.flaming_enabled(tac.game_dir) and not marker(tac.game_dir, RAIN_MARKER)

    def lines(self, tac, st, groups, carriers):
        if not ammo_enabled(tac.game_dir):
            return tac.flaming.lines(tac, st, groups, carriers) if SG.flaming_enabled(tac.game_dir) else []
        if self.off:
            return []
        now = st["tick"]
        carriers = carriers or {}
        for eid, c in carriers.items():
            self.seen[eid] = (now, c)
        fl_ok = self.flaming_ok(tac)
        tgt, skip = {}, set()
        for g in groups:
            for uid in g.get("units") or []:
                if g.get("task") == "attack" and g.get("target"):
                    tgt[uid] = g["target"]
                elif g.get("task") == "assault" and g.get("building") is not None:
                    tgt[uid] = ("b", g["building"], tuple(g.get("building_pos") or (0.0, 0.0)))
                elif g.get("task") == "release":
                    skip.add(uid)
        foes = tac.foes(st)
        # Z13z: carriers count also while the bridge reports them out of sight (flaming must not flicker with visibility)
        seen_e = [e for e in st["units"] if (e.get("side") or e["id"][:1]) == "E" and e.get("kind") != "ship"
                  and (e.get("men") or 0) > 0 and not e.get("routing")]
        own = tac.own(st)
        out = []
        for u in own:
            uid = u["id"]
            if uid in skip or uid in self.bad:
                continue
            ent = SG.ammo_table().get(u["type"])
            if ent is None:
                m = tac.db.get(u["type"]).get("missile") or {}
                fp = SG.flaming_projectile(u["type"], m.get("type"))[0] if m.get("type") in SG.FLAME_TYPES else None
                ent = {"flaming": fp} if fp else None
            opts = {k: ent[k] for k in ("flaming", "heavy", "whistling", "poison", "explosive") if (ent or {}).get(k)}
            if not opts:
                continue
            if u.get("ammo") is not None and u["ammo"] <= 0:
                continue
            art = is_art(tac, u, ent)
            rng, _mn = ranges(tac, u)
            t = tgt.get(uid)
            if t is None:
                inr = [e for e in foes if dist(pos(e), pos(u)) <= rng]
                # Z13z: a carrier within FLAME_EARLY_K of the range (in range or coming) goes first: flaming is loaded
                # before the tower comes into range (G13u2: the owner: "too late")
                kf = SG.FLAME_EARLY_K if ("flaming" in opts and fl_ok) else 1.0
                burn = [e for e in seen_e if dist(pos(e), pos(u)) <= kf * rng and self.carrier(e["id"], carriers, now)
                        and (art or not self.ram(e["id"], carriers))]
                if burn:
                    t = min(burn, key=lambda e: dist(pos(e), pos(u)))["id"]
                elif inr:
                    t = min(inr, key=lambda e: dist(pos(e), pos(u)))["id"]
                elif self.cur.get(uid) is not None:
                    continue   # Z13z: nothing to shoot at: keep the ammunition (G13u2: flaming on and off every 8 s)
            want, why = self.pick(tac, st, u, ent, opts, art, rng, t, carriers, foes, own, fl_ok, now)
            cur = self.cur.get(uid)
            if want == cur:
                continue
            if now - self.t.get(uid, -99) < AMMO_GAP_S:
                continue
            self.t[uid] = now
            tname = t[0] + str(t[1]) if isinstance(t, tuple) else (t or "-")
            if cur is not None:
                self.cur[uid] = None
                out.append("o=%s,ammo,normal,%s" % (uid, shot_of(ent.get("d"), None, art)))
                if cur == "flaming" and not art:
                    tac.log("Flaming: %s back to normal missiles (target %s carries no siege equipment)" % (uid, tname))
                else:
                    tac.log("Ammo: %s back to its default %s (%s)" % (uid, ent.get("d") or "projectile",
                                                                     why or "target %s" % tname))
                continue
            self.cur[uid] = want
            out.append("o=%s,ammo,flaming,%s" % (uid, shot_of(opts[want], want, art)))
            if want == "flaming" and isinstance(t, str) and self.carrier(t, carriers, now):
                c = carriers.get(t) or self.seen[t][1]
                e = st["by_id"].get(t)
                d = dist(pos(e), pos(u)) if e else 0.0
                tac.log("Flaming: %s shoots %s (%s, %s, %.0f m, range %.0f m), flaming missiles on" % (
                    uid, t, c["kind"], c["why"], d, rng))
            else:
                tac.log("Ammo: %s %s (%s) at %s: %s" % (uid, WORDS[want], opts[want], tname, why))
        return out

    def carrier(self, eid, carriers, now):
        return eid in carriers or now - self.seen.get(eid, (-9999, None))[0] <= SG.FLAME_STICKY_S

    def ram(self, eid, carriers):
        """Z13z4 (owner G13w3): against a ram normal arrows, flaming only against ladders, towers and tortoises."""
        c = carriers.get(eid) or (self.seen.get(eid) or (None, None))[1] or {}
        return AMMO_RAM_NORMAL and c.get("kind") == "ram"

    def pick(self, tac, st, u, ent, opts, art, rng, t, carriers, foes, own, fl_ok, now):
        """(kind or None, reason)."""
        if t is None:
            return None, "no target"
        fl = "flaming" in opts and fl_ok
        if isinstance(t, tuple):
            if fl and art:
                return "flaming", "burns the building"
            return None, "building"
        e = st["by_id"].get(t)
        if e is None:
            return None, "target gone"
        d = dist(pos(e), pos(u))
        if fl and self.carrier(t, carriers, now):
            if not art and self.ram(t, carriers):
                return None, "a ram: normal missiles (owner G13w3)"
            return "flaming", "siege equipment"
        r = tac.db.role_of(e)
        de = tac.db.get(e["type"])
        if fl and r == "elephant" and d <= AMMO_RANGE_K * proj_range(opts["flaming"], rng):
            return "flaming", "fire frightens elephants"
        others = [a for a in own if a["id"] != u["id"] and not is_art(tac, a)]
        melee = any(dist(pos(a), pos(e)) < AMMO_MELEE_M for a in others)
        foot = r in FOOT_ROLES
        if art:
            packed = foot and not melee and (e["men"] >= AMMO_PACK_MEN or any(
                f["id"] != e["id"] and dist(pos(f), pos(e)) < AMMO_PACK_M for f in foes))
            if packed:
                for k in ("explosive", "poison"):
                    if k in opts and d <= AMMO_RANGE_K * proj_range(opts[k], rng):
                        return k, "packed foot (%d men)" % e["men"]
            return None, "single or moving target"
        arm = tac.db.armour_ref(de)   # Z18d: reference scale (DeI); Venator's armour is about x14
        if "heavy" in opts and arm >= AMMO_HEAVY_ARMOUR and d <= AMMO_RANGE_K * proj_range(opts["heavy"], rng):
            return "heavy", "armour %d" % (de.get("armour") or 0) + ("" if de.get("armour_ref") is None else
                                                                      " (DeI scale %d)" % arm)
        if "whistling" in opts and melee and d <= AMMO_RANGE_K * proj_range(opts["whistling"], rng):
            return "whistling", "in melee with us (morale)"
        if "poison" in opts and foot and not melee and d <= AMMO_RANGE_K * proj_range(opts["poison"], rng):
            near = min((dist(pos(a), pos(e)) for a in others if tac.db.role_of(a) in
                        ("melee_inf", "spear_inf", "pike_inf", "special")), default=1e9)
            if near <= AMMO_POISON_LINE_M:
                return "poison", "weakens it before the clash"
        return None, "default fits"


class Artillery:
    """Places artillery in the field and picks its targets; siege attack targets after the gate."""

    def __init__(self):
        self.target = {}     # uid -> (target id, since)
        self.state = {}      # uid -> last note (logged on change)

    def note(self, tac, uid, txt):
        if self.state.get(uid) != txt:
            self.state[uid] = txt
            tac.log("Artillery: %s %s" % (uid, txt))

    def valid(self, tac, u, e, own, rng, mn):
        d = dist(pos(e), pos(u))
        if d > ART_RANGE_K * rng or d < mn + ART_MIN_EXTRA_M:
            return False
        return not any(dist(pos(a), pos(e)) < ART_FRIENDLY_M for a in own if a["id"] != u["id"])

    def score(self, tac, u, e, foes):
        r = tac.db.role_of(e)
        s = ROLE_SCORE.get(r, 40) + min(e["men"], 200) / 10.0
        if any(f["id"] != e["id"] and dist(pos(f), pos(e)) < AMMO_PACK_M for f in foes):
            s += 15.0
        mv = tac.motion(e["id"])
        if mv and mv[0] > 2.5:
            s -= 25.0
        return s - dist(pos(e), pos(u)) / 25.0

    def pick(self, tac, st, u, foes, own, rng, mn):
        now = st["tick"]
        uid = u["id"]
        cands = [e for e in foes if self.valid(tac, u, e, own, rng, mn)]
        if not cands:
            self.target.pop(uid, None)
            return None
        best = max(cands, key=lambda e: self.score(tac, u, e, foes))
        cur = self.target.get(uid)
        if cur:
            e = st["by_id"].get(cur[0])
            if e is not None and e in cands:
                if now - cur[1] < ART_STICK_S or self.score(tac, u, best, foes) < ART_SWITCH_K * self.score(tac, u, e, foes):
                    return e
        if not cur or cur[0] != best["id"]:
            self.target[uid] = (best["id"], now)
        return best

    def threat(self, tac, u, foes, own):
        """Nearest enemy that nobody holds and that is too close (None if none)."""
        holders = [a for a in own if not is_art(tac, a) and a["id"] != u["id"]]
        bad = []
        for e in foes:
            d = dist(pos(e), pos(u))
            lim = ART_CAV_SAFE_M if tac.db.role_of(e) in CAV_ROLES else ART_SAFE_M
            if d >= lim:
                continue
            if any(dist(pos(a), pos(e)) < ART_HELD_M for a in holders):
                continue
            bad.append((d, e))
        return min(bad, key=lambda x: x[0]) if bad else None

    def shelter(self, tac, u, e, own):
        """Point ART_SHELTER_M behind the nearest own foot unit, seen from the threat; else 80 m away from it."""
        foot = [a for a in own if not is_art(tac, a) and a["id"] != u["id"] and tac.db.role_of(a) in
                ("melee_inf", "spear_inf", "pike_inf", "special")]
        if foot:
            a = min(foot, key=lambda a: dist(pos(a), pos(u)))
            n = norm(a["x"] - e["x"], a["z"] - e["z"])
            if n != (0.0, 0.0):
                return (a["x"] + n[0] * ART_SHELTER_M, a["z"] + n[1] * ART_SHELTER_M), a["id"]
        n = norm(u["x"] - e["x"], u["z"] - e["z"]) or (0.0, -1.0)
        return (u["x"] + n[0] * 80.0, u["z"] + n[1] * 80.0), None

    def field_groups(self, tac, st, foes, center, fwd, lat, used):
        """Groups for own artillery in a field battle (instead of the missile groups)."""
        if not arty_enabled(tac.game_dir):
            return []
        own = tac.own(st)
        arts = [u for u in own if u["id"] not in used and not tac.is_general(u) and tac.eff_role(u) == "artillery"]
        groups = []
        n = len(arts)
        for k, u in enumerate(arts):
            uid = u["id"]
            used.add(uid)
            if u.get("ammo") is not None and u["ammo"] <= 0:
                spot = (center[0] - fwd[0] * (ART_BACK_M + 60.0), center[1] - fwd[1] * (ART_BACK_M + 60.0))
                groups.append({"name": "Artillery %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                               "shape": "line", "face": [spot[0] + fwd[0] * 100, spot[1] + fwd[1] * 100], "run": False})
                tac.notes[uid] = "artillery without ammunition, behind the army"
                self.note(tac, uid, "has no ammunition left, goes behind the army")
                continue
            rng, mn = ranges(tac, u)
            th = self.threat(tac, u, foes, own)
            if th is not None:
                sp, by = self.shelter(tac, u, th[1], own)
                groups.append({"name": "Artillery %s" % uid, "units": [uid], "task": "move", "to": list(sp),
                               "shape": "line", "face": [th[1]["x"], th[1]["z"]], "run": False})
                tac.notes[uid] = "artillery pulls back from %s (%.0f m)" % (th[1]["id"], th[0])
                self.note(tac, uid, "pulls back from %s (%.0f m, nobody holds it)%s" % (
                    th[1]["id"], th[0], " behind %s" % by if by else ""))
                self.target.pop(uid, None)
                continue
            e = self.pick(tac, st, u, foes, own, rng, mn)
            if e is not None:
                groups.append({"name": "Artillery %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                               "on_target_lost": "halt"})
                tac.notes[uid] = "artillery shoots %s" % e["id"]
                self.note(tac, uid, "shoots %s (%s, %.0f m, range %.0f)" % (
                    e["id"], tac.db.role_of(e), dist(pos(e), pos(u)), rng))
                continue
            off = (k - (n - 1) / 2.0) * ART_SPREAD_M
            spot = (center[0] - fwd[0] * ART_BACK_M + lat[0] * off, center[1] - fwd[1] * ART_BACK_M + lat[1] * off)
            if dist(pos(u), spot) > ART_SPOT_TOL_M:
                groups.append({"name": "Artillery %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                               "shape": "line", "face": [spot[0] + fwd[0] * 100, spot[1] + fwd[1] * 100], "run": False})
                tac.notes[uid] = "artillery goes behind the first line"
                self.note(tac, uid, "goes to its place %.0f m behind the first line" % ART_BACK_M)
            else:
                groups.append({"name": "Artillery %s" % uid, "units": [uid], "task": "halt"})
                tac.notes[uid] = "artillery waits for a target in range"
                self.note(tac, uid, "waits behind the first line, no target in range (%.0f m)" % rng)
        return groups

    def siege_job(self, att, st, u, gate, opened, foes):
        """Siege attack: None = shoot the main gate (as before). Once a gate is open: the towers that cover the gate and
        the docking pieces (nearest to the gate first), then packed enemies outside the city."""
        tac = att.tac
        if not arty_enabled(tac.game_dir) or not opened:
            return None
        c = tac.city
        go = gate.get("outside") or gate["pos"]
        docks = [p["pos"] for p, _f in (att.sector or {}).get("docks") or []]
        blds = st.get("buildings") or {}
        rng, mn = ranges(tac, u)
        towers = []
        for p in getattr(c, "pieces", []) or []:
            if p.get("cat") != "fort_tower":
                continue
            b = blds.get(p["k"])
            if b and b.get("health") is not None and b["health"] <= ART_BROKEN_HEALTH:
                continue
            if dist(p["pos"], go) <= ART_TOWER_COVER_M or any(dist(p["pos"], q) <= ART_TOWER_COVER_M for q in docks):
                towers.append(p)
        if towers:
            t = min(towers, key=lambda p: dist(p["pos"], go))
            self.note(tac, u["id"], "shoots tower %d at (%.0f, %.0f) (covers %s)" % (
                t["k"], t["pos"][0], t["pos"][1], gate["name"]))
            return ({"name": "Artillery %s" % u["id"], "units": [u["id"]], "task": "assault", "building": t["k"],
                     "building_pos": list(t["pos"]), "run": False}, "artillery shoots tower %d" % t["k"])
        own = tac.own(st)
        outside = [e for e in foes if c.is_inside(e["x"], e["z"]) is not True]
        e = self.pick(tac, st, u, outside, own, rng, mn)
        if e is not None:
            self.note(tac, u["id"], "shoots %s outside the walls" % e["id"])
            return ({"name": "Artillery %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                     "on_target_lost": "halt"}, "artillery shoots %s" % e["id"])
        self.note(tac, u["id"], "no tower and no target left, holds")
        return ({"name": "Artillery %s" % u["id"], "units": [u["id"]], "task": "halt"}, "artillery holds")


# --- learning from twai_log.txt
FAIL_RE = re.compile(r"Ammo (A\d+\.\d+) (\S+) failed")
ALLOFF_RE = re.compile(r"Ammo: the first 3 units all refused")


def parse_log_line(line):
    m = FAIL_RE.search(line)
    if m:
        return m.group(1), m.group(2), line.strip()[-160:]
    if ALLOFF_RE.search(line):
        return "*", "", "the bridge switched ammunition off for this battle"
    return None


class LogTail:
    """New lines of twai_log.txt every few seconds (own position, independent of the Z23 reader)."""

    def __init__(self, path, every_s=3.0):
        self.path = path
        self.every = every_s
        self.t = 0.0
        self.pos = None

    def poll(self, now=None):
        now = time.time() if now is None else now
        if now - self.t < self.every:
            return []
        self.t = now
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return []
        if self.pos is None or size < self.pos:
            self.pos = size if self.pos is None else 0
            if self.pos == size:
                return []
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                data = f.read(size - self.pos)
            self.pos = size
        except OSError:
            return []
        out = []
        for line in data.decode("utf-8", errors="replace").splitlines():
            r = parse_log_line(line)
            if r:
                out.append(r)
        return out
