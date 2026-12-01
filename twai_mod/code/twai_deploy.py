"""twai_deploy.py - Z26a (2026-11-08): deployment of the siege defence by teleport (TWAI defends a walled city).

Owner G13w2 (Tigranocerta, 08.11. 14:44): the game AI deployed 4 missile units 450 m from the attacked wall (2:25 min
walk, they arrived late); missiles reach the attacked wall in time only if they start there ("directly spawn there, or
don't walk and stand better"), and on the wall the formation must be dragged long so that all men face out.

The bridge (Z26a) writes phase=deploy until the battle starts and takes o=ID,teleport,x,z[,angle[,width]] only then
(unitcontroller:teleport_to_location, as in the game's lib_script_unit.lua). Python sends no other orders before the start.

Plan (once the city map is there, again when the attacker's layout changes, at most DEPLOY_MAX_PLANS times):
  * threatened wall sections: the attacker's land units in the state, each projected onto the walkway (line 28), clustered
    along the wall (carriers of towers and rams count DEPLOY_CARRIER_W); without enemy units the attacker's deployment
    zone of deployment_areas.xml (its point nearest to the city) gives the section;
  * likely tower lanes: the walkway point nearest to every carrier (width < EQUIP_WIDTH_M) and every siege vehicle (v=);
  * missiles to walkway places there (within 0.85 x range of the section, archer_clear (80 m, 60 m for javelins) from every
    lane, spread so that their fronts do not overlap); probe (DEPLOY_WALL_SHARE): half of them onto the walkway point with
    the outward angle and a long width (men / 2 ranks x 0.9 m, at most the straight wall section), the others to the stair
    foot inside below their place (the tactician sends them up by occupy_zone after the start); with
    twai_teleport_wall_bad.txt (a unit landed on the ground outside the wall once) all to the stair foot;
  * blocks behind the hot gates (heavy melee infantry first, as siege_assign), the other infantry as reserve inside behind
    the threatened section, cavalry behind it, the general behind the reserve; artillery and ships stay where they are;
  * every point inside the defender zone of deployment_areas.xml (the zone that holds the square).
One tick after a walkway teleport the unit is checked: on the wall (height), below the wall inside (kept, it goes up
after the start) or on the ground outside (marker twai_teleport_wall_bad.txt, never again, this unit to its stair foot).
The planned wall places go to the tactician (Tactician.deploy_homes): a missile unit below takes exactly that place by
occupy_zone after the start.

Z13z5 (G13w4 08.11. 23:17, Brundisium): the walkway teleports with height (ground + 15 m) landed on the ground as well
(height 2.3), and A1.11, teleported 24 m from its place, walked out of the West gate on its way up and was caught outside
(owner rule: "the archers still do not spawn on top as the game AI does"). The game's own siege script
(sc_siege_of_carthage/sc_main.lua, Deployment_Phase) puts its wall units on the walls with occupy_zone during the deployment.
So now: a missile unit the game already put on the wall within range of a threatened section stays there
(DEPLOY_KEEP_GAME_WALL); every other one is teleported to the stair foot below its wall place and gets occupy_zone at that
place during the deployment (DEPLOY_ZONE_IN_DEPLOY, the Carthage way); no more walkway teleports (DEPLOY_WALL_SHARE 0).
The stair foot is the ground end of the nearest wall door (twai_cs2 wall_door pipes) when one lies close.

Z13z6 (record battle 09.11. 08:47, the game AI defends Brundisium, no TWAI orders): during the deployment the defenders stand
in a placeholder block on the ground; at the first battle tick the game puts its own deployment in place (every archer unit
on the west wall near the attack, about 37 m wide, facing out; the infantry behind that wall; the general on the square).
A unit that TWAI commanded in the deployment is not placed by the game (G13w5: A1.14, never commanded, stood on the wall at
the start, the teleported ones did not). So by default (DEPLOY_SIEGE_GAME) TWAI gives no deployment orders in the siege
defence and takes over at the start (owner rule: "the game deploys, TWAI commands better"); DEPLOY_SIEGE_GAME False = the
Z13z5 deployment above.
"""
import os
import time

import twai_siege as SG
import twai_tactics as T
from twai_tactics import dist, pos, bearing_to, is_missile, is_cav, is_spear

DEPLOY_ON = True               # whole step off with False (or the bridge without cap teleport / phase line)
DEPLOY_SIEGE_GAME = True       # Z13z6 (owner 09.11., record battle 08:47 with the game AI defending Brundisium): the game
                               # deploys its own defence at the battle start (in the deployment the defenders stand in a
                               # placeholder block; at the first battle tick every archer unit stood on the wall near the
                               # attack, facing out, the infantry behind that wall); a unit TWAI commands in the deployment is
                               # not placed by the game. So TWAI gives no deployment orders and takes over at the start.
DEPLOY_WALL_SHARE = 0.0        # probe G13w3: this share of the wall missiles onto the walkway, the rest to the stair foot
                               # (Z13z5: 0, G13w4: walkway teleports landed on the ground even with height)
DEPLOY_KEEP_GAME_WALL = True   # Z13z5: a missile unit the game put on the wall within its range of a threatened section stays
DEPLOY_KEEP_K = 1.0            # ... "within range" = this many times its missile range from the section point
DEPLOY_ZONE_IN_DEPLOY = True   # Z13z5: occupy_zone at the wall place during the deployment (sc_siege_of_carthage does so)
DEPLOY_ZONE_DELAY_TICKS = 2    # ... this many ticks after its stair-foot teleport
DEPLOY_DOOR_FOOT = True        # Z13z5: the stair foot is the ground end of a wall door (twai_cs2 wall_door pipes) ...
DEPLOY_DOOR_FOOT_M = 45.0      # ... whose top lies this close to the wall place
DEPLOY_DOOR_PEN = 0.5          # ... and a wall place counts this many m farther per m its next door lies beyond 30 m
                               # (G13w4: A1.11's place was about 100 m from the next door; on its way up the game walked
                               # it out of the West gate)
DEPLOY_WALL_RANKS = 3          # long formation on the walkway: men / ranks ... (Z13z4, owner G13w3: the walkway grid is
                               # three deep on each side, one side faces in; so 3 ranks, all on the outer side; was 2)
DEPLOY_WALL_M_PER_MAN = 0.9    # ... x this many metres (owner rule: drag the formation long)
DEPLOY_WALL_W_MAX = 80.0       # never wider than this ...
DEPLOY_WALL_W_MIN = 8.0        # ... nor narrower
DEPLOY_PLACE_GAP_M = 6.0       # free metres between the fronts of two wall units
DEPLOY_PLACE_MIN_M = 25.0      # wall places at least this far apart (also the stair-foot units' later places)
DEPLOY_STEP_M = 5.0            # walkway samples every this many metres
DEPLOY_FOOT_MAX_M = 40.0       # a stair foot at most this far from its wall place
DEPLOY_GATE_M = 10.0           # the front of a long walkway unit ends at least this far from a gate
DEPLOY_FACE_PEN_M = 25.0       # a wall place facing 90 degrees away from the threatened section counts this many m farther
DEPLOY_CLUSTER_M = 150.0       # enemy wall points this close along the wall form one threatened section
DEPLOY_CARRIER_W = 3.0         # weight of a carrier (tower or ram) in a section, normal units 1
DEPLOY_RES_BEHIND_M = 45.0     # reserve this far inside behind the threatened section ...
DEPLOY_RES_STEP_M = 30.0       # ... this far apart along the wall
DEPLOY_CAV_BEHIND_M = 80.0     # cavalry this far behind
DEPLOY_GEN_BEHIND_M = 100.0    # the general this far behind the threatened section (behind the reserve)
DEPLOY_ZONE_TOL = 2.0          # map units (4 m) of tolerance at the edge of the defender zone
DEPLOY_REPLAN_M = 100.0        # plan again when the main section moved this far ...
DEPLOY_LANE_NEW_M = 60.0       # ... or a lane appeared this far from every old one
DEPLOY_MAX_PLANS = 4           # at most this many plans in one deployment
DEPLOY_GAP_TICKS = 5           # at least this many ticks between two plans
DEPLOY_RESEND_M = 5.0          # a unit is teleported again only when its point moved this far
DEPLOY_CHECK_TICKS = 2         # ticks after the teleport the landing is checked
DEPLOY_CHECK_MAX_TICKS = 8     # Z13z4 (G13w3: 2 ticks later the state still had the old places, "landed 395 m from its point"
                               # while the bridge logged the unit at its point): a unit far from its point is checked again
                               # until this many ticks
DEPLOY_WALK_Y_M = 15.0         # Z13z4: walkway teleport with this height above the unit's ground (G13w3: with height 0 every
                               # walkway teleport landed on the ground, 2.0 m; walls of the big cities 15 m, siege_ladder_15m)
DEPLOY_OFF_TARGET_M = 15.0     # landed this far from its point: logged
WALL_BAD_MARKER = "twai_teleport_wall_bad.txt"   # a unit landed on the ground outside the wall: stair foot only from now on


class Deployer:
    def __init__(self, tac, game_dir=None, log=None):
        self.tac = tac
        self.dir = game_dir
        self.log = log or (lambda s: None)
        self.plans = 0
        self.last_tick = None
        self.sig = None              # (main section point, lanes) of the last plan
        self.sent = {}               # uid -> (point, angle, width, kind, tick)
        self.checked = set()
        self.told = set()
        self.zone = None
        self._foot = {}
        self.kept = set()            # Z13z5: missiles the game put on the wall, left there
        self.zoned = {}              # Z13z5: uid -> (place, tick) of the occupy_zone order in the deployment
        self.zone_told = set()
        self.wall_bad = self._marker_there()

    # ------------------------------------------------------------------ helpers
    def _marker_there(self):
        try:
            return bool(self.dir) and os.path.exists(os.path.join(self.dir, WALL_BAD_MARKER))
        except OSError:
            return False

    def tell(self, key, text):
        if key not in self.told:
            self.told.add(key)
            self.log(text)

    def ready(self, st):
        """None when the deployment may run, else the reason (logged once)."""
        tac = self.tac
        if not DEPLOY_ON:
            return "switched off (DEPLOY_ON)"
        if not tac.siege_known_def():
            return "no siege defence"
        if DEPLOY_SIEGE_GAME:
            return ("the game AI deploys the defence at the battle start (archers on the walls near the attack, facing out); "
                    "TWAI takes over then (DEPLOY_SIEGE_GAME)")
        if st.get("phase") != "deploy":
            return "bridge without phase=deploy (pack older than Z26a, twai_phase_off.txt or events not registered)"
        if "teleport" not in (st.get("caps") or set()):
            return "bridge call teleport off (twai_teleport_off.txt / _bad.txt or pack older than Z26a)"
        if not tac.siege_def():
            return "wait"
        if not SG.has_walkway(tac.city):
            return "city map without walkway (hint line 28)"
        return None

    def defender_zone(self):
        """Polygons (map units) of the defender's deployment zone: the alliance whose smallest polygon holds the square."""
        if self.zone is not None:
            return self.zone
        c = self.tac.city
        zones = getattr(getattr(c, "city", None), "deploy", None) or {}
        pmx, pmy = self.tac._to_map(*c.plaza)
        best = None
        for al, ps in zones.items():
            for q in ps:
                if len(q) >= 3 and self.tac._in_poly(pmx, pmy, q):
                    a = abs(poly_area(q))
                    if best is None or a < best[0]:
                        best = (a, al)
        self.zone = [q for q in zones[best[1]] if len(q) >= 3] if best else []
        self.zone_al = best[1] if best else None
        self.attacker = [q for al, ps in zones.items() if best is None or al != best[1] for q in ps if len(q) >= 3]
        return self.zone

    def in_zone(self, p):
        zone = self.defender_zone()
        if not zone:
            c = self.tac.city
            return c.is_inside(*p) is not False or (c.wall_dist(*p) or 99.0) <= 8.0
        mx, my = self.tac._to_map(*p)
        return any(self.tac._in_poly(mx, my, q) or self.tac._poly_dist(mx, my, q) <= DEPLOY_ZONE_TOL for q in zone)

    def high(self, u):
        """Z13z5: the unit stands on the wall by height: against the ground nearby (tactician), else against the low
        quarter of all ground samples of the state (in the deployment few units stand near a manned wall)."""
        h = self.tac.elevated(u)
        if h is not None:
            return h
        a = u.get("alt")
        ys = sorted(p[2] for p in (getattr(self.tac, "ground_pts", None) or []))
        if a is None or not ys:
            return None
        return (a - ys[len(ys) // 4]) >= T.SIEGE_WALL_HEIGHT_M

    def ground_ok(self, p):
        return self.tac.city_cell_ok(*p) and self.in_zone(p)

    # ------------------------------------------------------------------ the attacker
    def threat(self, st):
        """(sections [(wall point, weight, n units)], lanes [wall point], why) from the attacker's units in the state, or from
        his deployment zone when no unit is known."""
        tac, c = self.tac, self.tac.city
        foes = [e for e in st["units"] if e["side"] == "E" and e["kind"] != "ship" and e["men"] > 0]
        lanes, pts = [], []
        for e in foes:
            if c.is_inside(e["x"], e["z"]) is True:
                continue
            wp = tac.wall_point(e["x"], e["z"])
            if wp is None:
                continue
            carrier = e.get("width") is not None and e["width"] < SG.EQUIP_WIDTH_M
            if carrier and all(dist(wp, q) > 20.0 for q in lanes):
                lanes.append(tuple(wp))
            pts.append((tuple(wp), DEPLOY_CARRIER_W if carrier else 1.0))
        for _i, v in sorted((st.get("vehicles") or {}).items()):
            if v.get("x") is None or c.is_inside(v["x"], v["z"]) is True:
                continue
            wp = tac.wall_point(v["x"], v["z"])
            if wp is not None and all(dist(wp, q) > 20.0 for q in lanes):
                lanes.append(tuple(wp))
        why = "%d enemy land units%s" % (len(pts), (", %d tower/ram lanes" % len(lanes)) if lanes else "")
        if not pts:
            self.defender_zone()
            best = None
            for q in self.attacker:
                for mx, my in q:
                    p = (2.0 * mx - 1024.0, 1024.0 - 2.0 * my)   # twai_stadt.to_game
                    d = c.wall_dist(*p)
                    if d is not None and c.is_inside(*p) is not True and (best is None or d < best[0]):
                        best = (d, p)
            if best is None:
                return [], [], "no enemy unit and no attacker zone"
            wp = tac.wall_point(*best[1])
            return [(tuple(wp), 1.0, 0)], [], "no enemy unit: the attacker's deployment zone is nearest at (%.0f, %.0f)" % best[1]
        sections = []
        for wp, w in sorted(pts, key=lambda pw: -pw[1]):
            for s in sections:
                if dist(wp, s["c"]) < DEPLOY_CLUSTER_M:
                    s["m"].append((wp, w))
                    tw = sum(x[1] for x in s["m"])
                    s["c"] = (sum(x[0][0] * x[1] for x in s["m"]) / tw, sum(x[0][1] * x[1] for x in s["m"]) / tw)
                    break
            else:
                sections.append({"c": wp, "m": [(wp, w)]})
        out = []
        for s in sections:
            p = tac.wall_point(*s["c"]) or s["c"]
            out.append((tuple(p), sum(x[1] for x in s["m"]), len(s["m"])))
        out.sort(key=lambda s: -s[1])
        return out, lanes, why

    # ------------------------------------------------------------------ places
    def long_width(self, u, q):
        w = u["men"] / float(DEPLOY_WALL_RANKS) * DEPLOY_WALL_M_PER_MAN
        cap = self.tac.wall_straight_len(q)
        if cap is not None and cap > 0:
            w = min(w, cap - 2.0)
        return round(max(DEPLOY_WALL_W_MIN, min(DEPLOY_WALL_W_MAX, w)), 1)

    def wall_places(self, missiles, sections, lanes, own_pos, pre_taken=()):
        """missiles: [(u, kind)] -> {uid: (place, width)}. Spread over the sections by weight, the heaviest first.
        pre_taken: (place, half width) of units that stay where they are (Z13z5)."""
        tac, c = self.tac, self.tac.city
        samples = [q for q in SG.wall_grid(c, DEPLOY_STEP_M) if self.in_zone(q)]
        tw = sum(s[1] for s in sections) or 1.0
        n = len(missiles)
        quota = [max(1 if i == 0 else 0, int(round(n * s[1] / tw))) for i, s in enumerate(sections)]
        while sum(quota) > n:
            i = max(range(len(quota)), key=lambda k: (quota[k] - n * sections[k][1] / tw, k))
            quota[i] -= 1
        while sum(quota) < n:
            quota[0] += 1
        order = []
        for i, k in enumerate(quota):
            order += [i] * k
        doors = SG.wall_doors(c) if DEPLOY_DOOR_FOOT else []
        taken = list(pre_taken)   # (place, half width)
        out = {}
        # the long walkway units first (they need the room on a straight section), then the stair-foot units
        todo = sorted(zip(missiles, order), key=lambda m: (0 if m[0][1] == "walk" else 1, m[1]))
        for (u, kind), si in todo:
            focus = sections[si][0]
            fo = SG.outward(c, focus)
            rng = tac.unit_range(u) or 120.0
            clear = tac.archer_clear(u)
            half0 = (u["men"] / float(DEPLOY_WALL_RANKS) * DEPLOY_WALL_M_PER_MAN) / 2.0 if kind == "walk" else DEPLOY_PLACE_MIN_M / 2.0
            spot = None
            for k_clear, k_reach, k_gap in ((1.0, 0.85, 1.0), (0.75, 0.85, 1.0), (0.75, 1.0, 1.0), (0.75, 1.0, 0.6)):
                best = None
                for q in samples:
                    d = dist(q, focus)
                    if d > k_reach * rng:
                        continue
                    if any(dist(q, l) < k_clear * clear for l in lanes):
                        continue
                    hw = min(half0, DEPLOY_WALL_W_MAX / 2.0)
                    if any(dist(q, g["pos"]) < (hw + DEPLOY_GATE_M if kind == "walk" else T.SIEGE_GATE_NO_M)
                           for g in c.gates):
                        continue   # a long front never over a gate house; a stair foot never in a gate's path
                    if kind != "walk" and self.foot_of(q) is None:
                        continue   # no walkable stair foot below it inside the defender zone
                    if any(dist(q, t) < k_gap * max(DEPLOY_PLACE_MIN_M, hw + th + DEPLOY_PLACE_GAP_M) for t, th in taken):
                        continue
                    score = d + 0.05 * dist(q, own_pos(u))
                    if DEPLOY_DOOR_FOOT and doors:
                        dd = min(dist(q, dr["top"]) for dr in doors)
                        score += DEPLOY_DOOR_PEN * max(0.0, dd - 30.0)
                    if fo is not None:
                        qo = SG.outward(c, q)
                        if qo is not None:   # a place on another wall face (around a corner) counts as farther
                            score += DEPLOY_FACE_PEN_M * (1.0 - max(-1.0, min(1.0, qo[0] * fo[0] + qo[1] * fo[1])))
                    if best is None or score < best[0]:
                        best = (score, q)
                if best is not None:
                    spot = best[1]
                    if k_clear < 1.0 or k_reach > 0.85 or k_gap < 1.0:
                        self.log("Deployment: %s gets a wall place only with %.0f m from the lanes / %.0f %% of its range%s" % (
                            u["id"], k_clear * clear, 100 * k_reach, " / closer to the next unit" if k_gap < 1.0 else ""))
                    break
            if spot is None:
                out[u["id"]] = (None, None, si)   # no wall place: inside within range of the section (plan)
                continue
            w = self.long_width(u, spot) if kind == "walk" else None
            taken.append((spot, (w / 2.0) if w else DEPLOY_PLACE_MIN_M / 2.0))
            out[u["id"]] = (spot, w, si)
        return out

    def foot_of(self, q):
        """Stair foot below the wall place q: walkable, inside the defender zone, at most DEPLOY_FOOT_MAX_M away, away from
        the gates; None if there is none (cached)."""
        key = (round(q[0], 1), round(q[1], 1))
        if key in self._foot:
            return self._foot[key]
        tac, c = self.tac, self.tac.city
        f = None
        if DEPLOY_DOOR_FOOT:
            # Z13z5: the ground end of the wall door nearest to the place (the game's way up)
            door = SG.nearest_door(c, q, DEPLOY_DOOR_FOOT_M)
            if door is not None and self.ground_ok(door["ground"]):
                f = tuple(door["ground"])
        if f is None:
            f = tac.foot_spot(q)
        if f is None or not self.ground_ok(f) or dist(f, q) > max(DEPLOY_FOOT_MAX_M, DEPLOY_DOOR_FOOT_M + 10.0):
            f = None
            for dd in (12.0, 18.0, 25.0, 32.0):
                p = tac.behind_spot(q, dd, [])
                if p is not None and self.ground_ok(p) and dist(p, q) <= DEPLOY_FOOT_MAX_M:
                    f = p
                    break
        if f is not None and any(dist(f, g["pos"]) < T.SIEGE_GATE_NO_M for g in c.gates):
            f = None
        self._foot[key] = tuple(f) if f is not None else None
        return self._foot[key]

    def behind(self, q, d, used, step=0):
        """Walkable point inside the defender zone about d metres behind the wall point q (towards the square), the j-th of a
        row along the wall (step), at least 18 m from every used point."""
        tac, c = self.tac, self.tac.city
        for j in ([0] if step == 0 else [step]) + [step + 1, step + 2, -step - 1, -step - 2]:
            base = q if j == 0 else (SG.walk_offset(c, q, abs(j) * DEPLOY_RES_STEP_M) or q)
            if j < 0:
                base = SG.walk_offset(c, q, -abs(j) * DEPLOY_RES_STEP_M) or base
            for dd in (d, d + 15.0, d - 15.0, d + 30.0):
                p = tac.behind_spot(base, dd, [])
                if p is not None and self.ground_ok(p) and all(dist(p, x) >= 18.0 for x in used):
                    return tuple(p)
        return None

    # ------------------------------------------------------------------ plan
    def plan(self, st):
        """{uid: (point, angle, width or None, kind, note)} and the wall places {uid: place}."""
        tac, c = self.tac, self.tac.city
        sections, lanes, why = self.threat(st)
        if not sections:
            return None, None, why
        own = [u for u in tac.own(st)]
        main = sections[0][0]
        self.log("Deployment: threatened wall sections %s; lanes %s (%s)" % (
            ", ".join("(%.0f, %.0f) weight %.0f" % (s[0][0], s[0][1], s[1]) for s in sections[:4]),
            ", ".join("(%.0f, %.0f)" % l for l in lanes) or "none", why))
        role = tac.eff_role
        miss = [u for u in own if is_missile(role(u)) and not is_cav(role(u)) and role(u) != "artillery"
                and not tac.is_general(u)]
        miss.sort(key=lambda u: (-(tac.unit_range(u) or 0), u["id"]))
        # Z13z5: missiles the game put on the wall within range of a threatened section stay there
        homes0, pre = {}, []
        if DEPLOY_KEEP_GAME_WALL:
            try:
                tac.update_ground(st)
            except Exception:  # noqa
                pass
            for u in list(miss):
                if u["id"] in self.sent:
                    continue   # teleported by an earlier plan: not "put there by the game"
                if self.high(u) is not True:
                    continue
                rng = tac.unit_range(u) or 120.0
                d = min(dist(pos(u), s[0]) for s in sections)
                if d > DEPLOY_KEEP_K * rng:
                    continue
                wp = tac.wall_point(*pos(u)) or pos(u)
                homes0[u["id"]] = tuple(wp)
                pre.append((tuple(wp), max(DEPLOY_PLACE_MIN_M, (u.get("width") or 20.0)) / 2.0))
                miss.remove(u)
                if u["id"] not in self.kept:
                    self.kept.add(u["id"])
                    self.log("Deployment: %s stays on the wall where the game put it at (%.0f, %.0f), %.0f m from the "
                             "threatened section (range %.0f m)" % (u["id"], u["x"], u["z"], d, rng))
        kinds = []
        for i, u in enumerate(miss):
            walk = (not self.wall_bad) and int((i + 1) * DEPLOY_WALL_SHARE) > int(i * DEPLOY_WALL_SHARE)
            kinds.append((u, "walk" if walk else "stair"))
        places = self.wall_places(kinds, sections, lanes, pos, pre)
        out, homes, used = {}, dict(homes0), []
        for u, kind in kinds:
            pl = places.get(u["id"])
            if pl is None:
                continue
            q, w, si = pl
            if q is None:
                focus = sections[si][0]
                g = tac.near_fight_spot(u, focus, tac.unit_range(u) or 120.0)
                if g is not None and self.ground_ok(g) and all(dist(g, x) >= 18.0 for x in used):
                    used.append(tuple(g))
                    out[u["id"]] = (tuple(g), bearing_to(g, focus), None, "ground",
                                    "inside within range of the section (no free wall place)")
                else:
                    self.log("Deployment: no free wall place and no place inside for %s near (%.0f, %.0f): stays" % (
                        u["id"], focus[0], focus[1]))
                continue
            face = tac.wall_face(q)
            homes[u["id"]] = q
            if kind == "walk":
                out[u["id"]] = (q, bearing_to(q, face), w, "walk", "onto the walkway, %.0f m wide, facing out" % w)
            else:
                f = self.foot_of(q)
                if f is not None and any(dist(f, x) < 15.0 for x in used):
                    # Z13z5: two places share one wall door: the second one to the ground below its own place
                    f2 = tac.foot_spot(q)
                    f = tuple(f2) if (f2 is not None and self.ground_ok(f2) and dist(f2, q) <= DEPLOY_FOOT_MAX_M
                                      and all(dist(f2, x) >= 15.0 for x in used)) else f
                if f is None:
                    self.log("Deployment: %s has no stair foot below (%.0f, %.0f) in the zone: stays" % (u["id"], q[0], q[1]))
                    homes.pop(u["id"], None)
                    continue
                used.append(tuple(f))
                out[u["id"]] = (tuple(f), bearing_to(f, face), None, "stair",
                                "to the stair foot below its wall place (%.0f, %.0f)" % (q[0], q[1]))
        # blocks behind the hot gates, the strongest melee infantry first (as siege_assign)
        fighters = [u for u in own if not (tac.is_general(u) or is_cav(role(u)) or is_missile(role(u))
                                           or role(u) in ("elephant", "chariot", "artillery", "ship"))]

        def strength(u):
            d = tac.db.get(u["type"])
            return d.get("melee_defence", 8) + T.UnitDB.armour_ref(d, 20) / 5.0

        def phalanx(u):
            return is_spear(tac.db.get(u["type"]), tac.db.role_of(u)) or any(
                k in T.PHALANX for k in (tac.db.get(u["type"]).get("active_abilities") or []))

        enemies = [{"id": "s%d" % i, "x": s[0][0], "z": s[0][1]} for i, s in enumerate(sections)]
        hot = sorted([g for g in c.gates if g["name"] in tac.hot_gates(enemies)],
                     key=lambda g: min(dist(g["pos"], s[0]) for s in sections))
        free = list(fighters)
        for g in hot:
            if not free:
                break
            spot, fpt = tac.block_spot(g)
            best = max(free, key=lambda u: (1 if phalanx(u) else 0, strength(u) * 10 - dist(pos(u), spot) / 20.0))
            if not self.ground_ok(spot):
                self.log("Deployment: block place of %s (%.0f, %.0f) outside the defender zone, no block teleport" % (
                    g["name"], spot[0], spot[1]))
                continue
            free.remove(best)
            used.append(tuple(spot))
            out[best["id"]] = (tuple(spot), bearing_to(spot, fpt), T.SIEGE_BLOCK_W, "block",
                               "blocks %s inside, parallel to the wall" % g["name"])
        # reserve behind the main section, cavalry and the general further back
        for j, u in enumerate(sorted(free, key=lambda u: -strength(u))):
            p = self.behind(main, DEPLOY_RES_BEHIND_M, used, j)
            if p is None:
                continue
            used.append(p)
            out[u["id"]] = (p, bearing_to(p, main), None, "reserve", "reserve behind the threatened section")
        cav = [u for u in own if (is_cav(role(u)) or role(u) in ("elephant", "chariot")) and not tac.is_general(u)]
        for j, u in enumerate(cav):
            p = self.behind(main, DEPLOY_CAV_BEHIND_M, used, j)
            if p is None:
                continue
            used.append(p)
            out[u["id"]] = (p, bearing_to(p, main), None, "cav", "cavalry behind the reserve")
        gen = [u for u in own if tac.is_general(u)]
        for u in gen[:1]:
            p = self.behind(main, DEPLOY_GEN_BEHIND_M, used, 0)
            if p is not None:
                used.append(p)
                out[u["id"]] = (p, bearing_to(p, main), None, "general", "general behind the reserve")
        for k, v in list(out.items()):
            if v[1] is None:
                out[k] = (v[0], 0.0) + v[2:]
        self.sig = (main, list(lanes))
        return out, homes, why

    def changed(self, st):
        sections, lanes, _why = self.threat(st)
        if not sections or self.sig is None:
            return False
        main, old = self.sig
        if dist(sections[0][0], main) > DEPLOY_REPLAN_M:
            return "the main section moved from (%.0f, %.0f) to (%.0f, %.0f)" % (main[0], main[1], sections[0][0][0], sections[0][0][1])
        new = [l for l in lanes if all(dist(l, o) > DEPLOY_LANE_NEW_M for o in old)]
        if new:
            return "a new lane at (%.0f, %.0f)" % new[0]
        return False

    # ------------------------------------------------------------------ step
    def step(self, st):
        """Called every deployment tick; returns the teleport order lines."""
        why = self.ready(st)
        if why is not None:
            if why != "wait":
                self.tell("no:" + why, "Deployment: no teleport (%s)" % why)
            return []
        tac = self.tac
        tac.update_caps(st)
        now = st["tick"]
        lines = self.check(st)
        lines += self.zone_step(st)
        go = None
        if self.plans == 0:
            go = "first plan"
        elif self.plans < DEPLOY_MAX_PLANS and now - (self.last_tick or -999) >= DEPLOY_GAP_TICKS:
            go = self.changed(st)
        if not go:
            return lines
        out, homes, why = self.plan(st)
        self.last_tick = now
        if out is None:
            self.tell("noplan:" + why, "Deployment: no plan (%s)" % why)
            return lines
        self.plans += 1
        self.log("Deployment plan %d (%s): %d units, %d wall places%s" % (
            self.plans, go, len(out), len(homes), " (stair foot only: %s)" % WALL_BAD_MARKER if self.wall_bad else ""))
        tac.deploy_homes = dict(homes)
        for uid, (p, a, w, kind, note) in sorted(out.items()):
            old = self.sent.get(uid)
            if old is not None and dist(old[0], p) < DEPLOY_RESEND_M and old[3] == kind:
                continue
            u0 = st["by_id"].get(uid) if "by_id" in st else None
            y = None
            if kind == "walk" and DEPLOY_WALK_Y_M and u0 is not None and u0.get("alt") is not None:
                y = float(u0["alt"]) + DEPLOY_WALK_Y_M
            lines.append(teleport_line(uid, p, a, w, y))
            self.sent[uid] = (p, a, w, kind, now)
            self.checked.discard(uid)
            self.zoned.pop(uid, None)
            self.log("Deployment: %s %s at (%.0f, %.0f) angle %.0f%s" % (
                uid, note, p[0], p[1], a, (" width %.0f" % w) if w else ""))
        return lines

    def check(self, st):
        """Landing of the teleported units (DEPLOY_CHECK_TICKS later): walkway units on the wall, below it or outside."""
        tac, c = self.tac, self.tac.city
        lines = []
        now = st["tick"]
        try:
            tac.update_ground(st)
        except Exception:  # noqa
            pass
        for uid, (p, a, w, kind, t0) in sorted(self.sent.items()):
            if uid in self.checked or now - t0 < DEPLOY_CHECK_TICKS:
                continue
            u = st["by_id"].get(uid) if "by_id" in st else None
            if u is None:
                continue
            d = dist(pos(u), p)
            if d > DEPLOY_OFF_TARGET_M and now - t0 < DEPLOY_CHECK_MAX_TICKS:
                continue   # Z13z4: the state may still show the place before the teleport
            self.checked.add(uid)
            alt = u.get("alt")
            if kind != "walk":
                if d > DEPLOY_OFF_TARGET_M:
                    self.log("Deployment: %s landed %.0f m from its point (%.0f, %.0f): at (%.0f, %.0f)" % (
                        uid, d, p[0], p[1], u["x"], u["z"]))
                continue
            up = tac.own_on_wall(u)   # by height against the ground nearby, else by the distance to the wall line
            ins = c.is_inside(u["x"], u["z"])
            wd = c.wall_dist(u["x"], u["z"])
            if up:
                self.log("Deployment check: %s stands on the wall at (%.0f, %.0f), height %s, %.0f m from its point, width %s "
                         "(owner rule: do all men face out?)" % (uid, u["x"], u["z"], "%.1f" % alt if alt is not None else "?",
                                                                 d, "%.0f" % u["width"] if u.get("width") else "?"))
            elif ins is False and (wd is None or wd > T.SIEGE_OWN_ON_WALL_M):
                self.wall_bad = True
                txt = "%s %s landed on the ground outside the wall at (%.0f, %.0f), height %s, asked (%.0f, %.0f)" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), uid, u["x"], u["z"], alt, p[0], p[1])
                try:
                    if self.dir:
                        with open(os.path.join(self.dir, WALL_BAD_MARKER), "a", encoding="utf-8") as f:
                            f.write(txt + "\n")
                except OSError as e:
                    self.log("Deployment: %s not written: %s" % (WALL_BAD_MARKER, e))
                self.log("Deployment check: %s: never again onto the walkway, stair foot only (%s)" % (txt, WALL_BAD_MARKER))
                q = (tac.deploy_homes or {}).get(uid) or p
                f = tac.foot_spot(q)
                if f is not None and self.ground_ok(f):
                    lines.append(teleport_line(uid, f, bearing_to(f, tac.wall_face(q)) or 0.0, None))
                    self.sent[uid] = (tuple(f), a, None, "stair", now)
                    self.log("Deployment: %s to the stair foot at (%.0f, %.0f) instead" % (uid, f[0], f[1]))
            else:
                self.log("Deployment check: %s stands below the wall inside at (%.0f, %.0f), height %s (not on the walkway; "
                         "it goes up by occupy_zone after the start)" % (uid, u["x"], u["z"], alt))
        return lines


    def zone_step(self, st):
        """Z13z5: occupy_zone at the wall place for every missile unit teleported to its stair foot, DEPLOY_ZONE_DELAY_TICKS
        after the teleport (as the game's sc_siege_of_carthage does in its Deployment_Phase); the landing is checked by
        height a few ticks later. If the game only walks it up after the start, the tactician's occupy_zone does the same."""
        tac = self.tac
        if not DEPLOY_ZONE_IN_DEPLOY or "zone" not in (st.get("caps") or set()):
            return []
        now = st["tick"]
        lines = []
        homes = tac.deploy_homes or {}
        for uid, (p, a, w, kind, t0) in sorted(self.sent.items()):
            q = homes.get(uid)
            if kind != "stair" or q is None:
                continue
            u = st["by_id"].get(uid) if "by_id" in st else None
            if u is None:
                continue
            z = self.zoned.get(uid)
            if z is None:
                if now - t0 < DEPLOY_ZONE_DELAY_TICKS or dist(pos(u), p) > DEPLOY_OFF_TARGET_M + 10.0:
                    continue   # wait until the state shows it at its stair foot
                lines.append("o=%s,zone,%.1f,%.1f,run" % (uid, q[0], q[1]))
                self.zoned[uid] = (tuple(q), now)
                self.log("Deployment: %s occupy_zone onto its wall place (%.0f, %.0f) during the deployment "
                         "(the game's Carthage script does so)" % (uid, q[0], q[1]))
                continue
            if uid in self.zone_told:
                continue
            try:
                tac.update_ground(st)
            except Exception:  # noqa
                pass
            if self.high(u) is True:
                self.zone_told.add(uid)
                self.log("Deployment check: %s is on the wall after occupy_zone in the deployment at (%.0f, %.0f), "
                         "height %s" % (uid, u["x"], u["z"], u.get("alt")))
            elif now - z[1] >= DEPLOY_CHECK_MAX_TICKS:
                self.zone_told.add(uid)
                self.log("Deployment check: %s still below at (%.0f, %.0f) %d ticks after occupy_zone in the deployment "
                         "(the game moves it only after the start, the tactician sends occupy_zone again then)" % (
                             uid, u["x"], u["z"], now - z[1]))
        return lines


def teleport_line(uid, p, angle, width, y=None):
    s = "o=%s,teleport,%.1f,%.1f,%.0f" % (uid, p[0], p[1], angle or 0.0)
    if width or y is not None:
        s += ",%.1f" % (width or 0.0)
    if y is not None:
        s += ",%.1f" % y   # Z13z4: height (bridge Z13z4; older bridges ignore the 7th field)
    return s


def poly_area(q):
    a = 0.0
    for i in range(len(q)):
        x1, y1 = q[i]
        x2, y2 = q[(i + 1) % len(q)]
        a += x1 * y2 - x2 * y1
    return a / 2.0
