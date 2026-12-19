"""twai_fort.py - FORT1 (owner 26.11., game test 20261126_125743, battle at 14:00): fort battles (fortify stance).

Why: Epirus (TWAI) stood in the fortify stance at Brundisium and Rome attacked. The campaign said land_normal (the
stance is not in the pending battle and the Rome II script interface has no stance call: empire.retail.dll lists none),
so TWAI saw a plain field battle: default plan "form a line, advance and attack" out of the fort.

Data: a fort battle is the game's encampment tile (terrain/tiles/battle/encampments/encampment_<culture>_8x8 in the
map dump twai_karten, tiles_rome2.pack or tiles.pack). All four cultures share the same palisade: 56 fort_wall pieces
(siege_barricade_wall_1/2, about 10 m each) around a square of about 140 m, 4 corner watch towers (fort_tower), a
plaza capture point in the middle, 3 openings of about 20 m, each with a short screen wall about 21 m in front of it,
the defender zone a box around the fort and the attacker zone the rest of the map. The tile uses the city frame
(twai_stadt.to_game): in the game test the fort stood at x -79..60, z 381..519 and all 12 TWAI units stood inside.

Detection (check, Commander hook in the deployment and every tick until decided; groups calls it too): a campaign
field battle (kind field, not land_ambush or a sally, no city map) is a fort battle when the units stand as the
encampment tile deploys them: the defender side at least FORT1_ZONE_MIN in the defender zone and FORT1_IN_MIN inside
the palisade, the attacker side FORT1_ZONE_MIN in the attacker zone. Placeholders (all units on one spot before the
deployment) wait; without enough seen enemies the check waits until FORT1_DECIDE_S after the battle start. The
campaign role must agree. Then tac.battle gets "fort": "defender" or "attacker" (kind stays "field", so the field
modules keep working) and a FORT BATTLE text; the Commander reloads the prompt (strategy_field + strategy_settlement +
strategy_fort.md) and asks for a review when a plan is already there.

Defence (owner 26.11.): the pikes stand IN the gaps of the palisade, facing out, then hoplites, spears and other heavy
foot when there are more gaps than pikes (twai_village holder order and threat ranking, one or two per gap; the second
stands behind the first, the opening is narrow). They fight only enemies at their gap. Archers (missile type arrow,
settlement.8) stand FORT1_ARCHER_IN_M behind the walls that face the threat and shoot over the palisade; other missile
foot stands behind the holders of the two most threatened gaps. Riders, chariots and elephants go OUT through a free
gap to the flanks of the fort (left and right of his mass) and harass: the rear of an enemy that fights at a gap
first, then his missiles and artillery without spear cover, else they wait on the flank. A rider that is threatened
(enemy riders, spears or pikes at least FORT1_THREAT_K as strong within FORT1_THREAT_M, or under FORT1_LOW_SHARE of its
men) comes back in through the nearest free gap and stays inside as a reserve rider. The holders of a gap step aside
while one of our riders passes it and no enemy is near. Elephants in the fight belong to E1 (twai_elephant, earlier
in the step). The general stays at the centre, the reserve inside helps an outnumbered gap or attacks what broke in.
No field battle in front of the fort (FORT1_FIELD_RATIO None, owner question).
Attack: twai_village's gap attack with the fort model (mass on all gaps or quality through one; the game's path finding
goes round the screens), its groups and logs named FORT1.
Level easy: local_plan (twai_localplan hook). Briefing: start_lines (twai_startplan.start_text).
Groups "FORT1 ..." (twai_arbiter.OWNERS row, twai_cavhold.EXEMPT so CS1 and CH1 leave the riders alone).
Switch FORT1_ON: off, nothing changes. Never raises ("FORT1 error: ..."). No import of twai_tactics. Numbers marked
guessed are TWAI guesses."""
import math
import os
import sys

import twai_strength as STR1M   # STR1 fix 09.12.
import twai_village as VIL
import twai_genabil as GA   # GA3s: the general's step-up for rally and inspire
import twai_attmaps as AM   # CITY-ATT: Attila encampment tiles
import twai_fort2 as F2   # FORT2: any palisade square, towers, breaches, go out by mass, sorties by ratio

FORT1_ON = True
FORT1_TILES = ("encampments/encampment_roman_8x8", "encampments/encampment_greek_8x8",
               "encampments/encampment_eastern_8x8", "encampments/encampment_barbarian_8x8")
FORT1_TILES = AM.fort_tiles(FORT1_TILES)   # CITY-ATT: Attila encampment tiles (Rome II: the list above)
FORT1_PACKS = ("tiles_rome2.pack", "tiles.pack")   # the encampment tiles are in these packs of the map dump
FORT1_NOT_TYPES = ("land_ambush", "land_sally")
FORT1_WALL_TOL_M = 6.0      # guessed: a unit this close to the palisade square counts as inside
FORT1_ZONE_TOL_M = 10.0     # as VIL1_ZONE_TOL_M
FORT1_ZONE_MIN = 0.9        # guessed: share of each side in its deployment zone of the encampment tile
FORT1_IN_MIN = 0.5          # guessed: share of the defenders inside the palisade (the rest may stand in front)
FORT1C_ON = True            # FORT1c fix 19.12.: we attack and his only seen unit stands inside: a fort battle
FORT1_DECIDE_S = 5          # guessed: game seconds after the battle start, then a missing layout means no fort
FORT1_SPREAD_M = 20.0       # placeholder before the deployment (as VIL1_SPREAD_M)
FORT1_GAP_K = 1.5           # guessed: a jump over this many piece spacings along a wall line is an opening
FORT1_SCREEN_MAX = 3        # a wall line of at most this many pieces is a screen in front of a gap
FORT1_HOLD_IN_M = 3.0       # guessed: the first holder stands this far inside the opening
FORT1_SECOND_M = 14.0       # guessed: a second holder this far behind the first (the opening is about 20 m)
FORT1_ASIDE_M = 10.0        # guessed: a holder that makes way stands this far beside the opening, inside
FORT1_ARCHER_IN_M = 8.0     # guessed: archers this far behind the wall
FORT1_ARCHER_STEP_M = 22.0  # guessed: archers this far apart along the wall
FORT1_ARCHER_GAP_M = 15.0   # guessed: no archer place this close to a gap (the holders stand there)
FORT1_OUT_M = 70.0          # guessed: the flank spot of the riders this far outside the palisade
FORT1_ROUND_M = 8.0         # guessed: the way round a screen passes its end this far away
FORT1_WAY_M = 12.0          # guessed: a waypoint this close is passed
FORT1_PASSED_M = 20.0       # guessed: a rider this far outside its gap is out
FORT1_THREAT_M = 70.0       # guessed: an enemy rider, spear or pike unit this close ...
FORT1_THREAT_K = 0.8        # guessed: ... with at least this share of the rider's power is a threat
FORT1_LOW_SHARE = 0.5       # guessed: a rider under this share of its start men goes back in
FORT1_GAP_FREE_M = 50.0     # guessed: a gap is free for a ride while no enemy stands this close to it
FORT1_CLEAR_M = 60.0        # guessed: the holders make way while one of our riders on its way is this close to the gap
FORT1_HARASS_M = 350.0      # guessed: riders harass targets this close to the fort
FORT1_COVER_M = 50.0        # guessed: an enemy missile unit with his spears this close is covered (no charge)
FORT1_KEEP_FRAC = 0.8       # javelin riders throw from this share of their range (as CS1)
FORT1F_ON = True            # FORT1f (game test 20261207_114542 battle A): general, waiting riders, reserve and missile
#                             points inside go out as free single points (the executor's resolve_overlaps shifted stacked
#                             points 35-200 m back, out of the palisade); reserve and riders on VIL4e's sticky ring round
#                             the reserve point, the general on the plaza
FORT1F_FIGHT_ON = True      # FORT1f (owner 07.12.: "they attacked my units at close distance and opened their back"): a
FORT1F_GAP_DEPTH_M = 10.0   # gap holder fights only an enemy in its gap: at most this far outside the gap line (guessed)
FORT1F_GAP_SIDE_M = 10.0    # and at most this far beside the opening (guessed); the old rule: any enemy within 30 m
FORT1_FIELD_RATIO = None    # owner 26.11.: hold the gaps; a field battle in front (settlement.11) only with an answer
SRC = "FORT1"
REASON = "battle type corrected: fort battle (fortify stance), hold or take the palisade gaps"
SPEAR_ROLES = ("spear_inf", "pike_inf")
LARGE = ("elephant", "chariot")
_MODELS = {}


def _S():
    return VIL._S()


from twai_unitq import dist_pt as _d


from twai_unitq import add_scaled1 as _add


from twai_unitq import dot2 as _dot


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- fort model (encampment tile)

def load_city(karten, tile):
    """twai_stadt.City of an encampment tile (folder tile/<last part>) from FORT1_PACKS, or None."""
    S = _S()
    size = tile.split("/")[-1]
    c = S.City(karten, tile, size)
    c.dirs = [os.path.join(karten, p, "terrain", "tiles", "battle", *(tile.split("/") + [size])) for p in FORT1_PACKS]
    if not c.file("building_list"):
        return None
    return c.load(S.categories())


def wall_lines(walls):
    """Palisade lines from the fort_wall pieces (map units): (main lines, screens, piece spacing). A line: horiz (the
    pieces run along x), c (the fixed coordinate), vals (sorted)."""
    lines = []
    for b in walls:
        horiz = abs(math.sin(math.radians(b.get("dir") or 0.0))) > 0.7
        c, v = (b["y"], b["x"]) if horiz else (b["x"], b["y"])
        ln = next((l for l in lines if l["horiz"] == horiz and abs(l["c"] - c) <= 1.5), None)
        if ln is None:
            ln = {"horiz": horiz, "c": c, "vals": []}
            lines.append(ln)
        ln["vals"].append(v)
    diffs = []
    for l in lines:
        l["vals"].sort()
        diffs += [b - a for a, b in zip(l["vals"], l["vals"][1:]) if b - a > 0.5]
    step = sorted(diffs)[len(diffs) // 2] if diffs else 5.0
    main = [l for l in lines if len(l["vals"]) > FORT1_SCREEN_MAX]
    return main, [l for l in lines if len(l["vals"]) <= FORT1_SCREEN_MAX], step


class FortModel(VIL.VillageModel):
    """twai_village.VillageModel of an encampment tile: plaza, palisade square (rect, game x0, x1, z0, z1), sides,
    corner towers, gaps from the wall pieces (VIL1 gap fields plus lat, screen, ways round the screen, side)."""

    def finish(self):
        S = _S()
        c = self.city
        pl = [p for p in c.capture if p.get("key") == "capture_point_plaza"]
        if pl:
            self.plaza, self.plaza_r = S.to_game(pl[0]["x"], pl[0]["y"]), 2 * (pl[0].get("radius") or 0)
        walls = [b for b in c.buildings if b.get("cat") == "fort_wall"]
        self.towers = [S.to_game(b["x"], b["y"]) for b in c.buildings if b.get("cat") == "fort_tower"]
        if F2.on():   # FORT2: the palisade square fitted in any turn and shift (no closed square: no gaps)
            F2.fit(self, walls)
            return
        self.main, self.screens, self.step = wall_lines(walls)
        hz = [l["c"] for l in self.main if l["horiz"]]
        vt = [l["c"] for l in self.main if not l["horiz"]]
        if len(hz) < 2 or len(vt) < 2:
            hz, vt = [b["y"] for b in walls] or [0.0], [b["x"] for b in walls] or [0.0]
        self.box = (min(vt), max(vt), min(hz), max(hz))   # map x0, x1, y0, y1
        gx0, gz1 = S.to_game(self.box[0], self.box[2])
        gx1, gz0 = S.to_game(self.box[1], self.box[3])
        self.rect = (gx0, gx1, gz0, gz1)
        self.centre = ((gx0 + gx1) / 2.0, (gz0 + gz1) / 2.0)
        if not pl or not self.inside_tol(self.plaza, 0.0):
            self.plaza = self.centre
        self.sides = self._sides()
        self.gaps = fort_gaps(self)
        dz = [al for al, qs in self.zones.items() if VIL.in_zone(self.plaza, qs)]
        self.def_zone = dz[0] if len(dz) == 1 and len(self.zones) >= 2 else None
        self.ring = [(gx0, gz0), (gx1, gz0), (gx1, gz1), (gx0, gz1)]
        self.ring_r = max([g["dist"] for g in self.gaps] or [_d(self.plaza, (gx1, gz1))])

    def inside_tol(self, p, tol=FORT1_WALL_TOL_M):
        if getattr(self, "frame2", None) is not None:   # FORT2: the fitted (maybe turned) palisade
            return F2.inside(self, p, tol)
        x0, x1, z0, z1 = self.rect
        return x0 - tol <= p[0] <= x1 + tol and z0 - tol <= p[1] <= z1 + tol

    def is_inside(self, x, z):
        return self.inside_tol((x, z), 0.0)

    def _sides(self):
        S = _S()
        out = []
        for l in self.main:
            lo, hi = (self.box[0], self.box[1]) if l["horiz"] else (self.box[2], self.box[3])
            a = S.to_game(lo, l["c"]) if l["horiz"] else S.to_game(l["c"], lo)
            b = S.to_game(hi, l["c"]) if l["horiz"] else S.to_game(l["c"], hi)
            mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            o = VIL._norm(*(_sub(mid, self.centre)))
            o = (0.0, 1.0 if o[1] > 0 else -1.0) if l["horiz"] else (1.0 if o[0] > 0 else -1.0, 0.0)
            out.append({"name": S.NAME8[S._dir_idx(o[0], o[1])] + " wall", "a": a, "b": b, "mid": mid, "out": o,
                        "line": l})
        return out

    def text(self):
        x0, x1, z0, z1 = self.rect
        L = ["FORT (fortify stance) from the game's encampment map: a wooden palisade square from (%d,%d) to (%d,%d), "
             "%d corner towers, centre (%d,%d). The palisade cannot be crossed; the gaps are the only ways in." % (
                 round(x0), round(z0), round(x1), round(z1), len(self.towers), round(self.plaza[0]),
                 round(self.plaza[1]))]
        L.append("Gaps (each with a short screen wall in front, go round it): " + "; ".join(
            "%s (%d,%d) %d m wide" % (g["name"], round(g["pt"][0]), round(g["pt"][1]), round(g["width"]))
            for g in self.gaps) + ".")
        return "\n".join(L)


def fort_gaps(m, game=None, snap=None):
    """Openings between neighbouring wall pieces of the main lines (also at a corner), VIL1 gap fields plus lat,
    screen (metres out to the screen wall or None), ways (one point round each end of the screen, or one in front)
    and side (the wall name). game(u, v) turns frame numbers into a game point (default S.to_game) and snap(vector) cleans the
    lateral vector (default none): twai_fort2 passes its fitted frame."""
    S = _S()
    to_game = S.to_game if game is None else game
    step = m.step
    raw = []
    for sd in m.sides:
        l = sd["line"]
        lo, hi = (m.box[0], m.box[1]) if l["horiz"] else (m.box[2], m.box[3])
        vals = l["vals"]
        ext = ([lo] if vals[0] - lo > 1.0 else []) + vals + ([hi] if hi - vals[-1] > 1.0 else [])
        for a, b in zip(ext, ext[1:]):
            if b - a <= FORT1_GAP_K * step:
                continue
            mid = (a + b) / 2.0
            pt = to_game(mid, l["c"]) if l["horiz"] else to_game(l["c"], mid)
            out = sd["out"]
            lat = (out[1], -out[0]) if snap is None else snap((out[1], -out[0]))
            screen, lats = None, []
            for sc in m.screens:
                if sc["horiz"] != l["horiz"]:
                    continue
                qs = [to_game(v, sc["c"]) if sc["horiz"] else to_game(sc["c"], v) for v in sc["vals"]]
                so = _dot(_sub(qs[0], pt), out)
                sl = [_dot(_sub(q, pt), lat) for q in qs]
                if so > 1.0 and min(sl) - step < (b - a) and max(sl) + step > -(b - a):
                    screen, lats = so, sl
                    break
            if screen is not None:
                half = 2 * step / 2.0
                ways = [_add(_add(pt, out, screen / 2.0), lat, max(lats) + half + FORT1_ROUND_M),
                        _add(_add(pt, out, screen / 2.0), lat, min(lats) - half - FORT1_ROUND_M)]
            else:
                ways = [_add(pt, out, 15.0)]
            raw.append({"nodes": [], "pt": pt, "width": 2.0 * max(0.0, b - a - step), "out": out, "lat": lat,
                        "inner": _add(pt, out, -25.0), "dist": _d(pt, m.plaza), "screen": screen, "ways": ways,
                        "side": sd["name"], "dir": S._dir_idx(pt[0] - m.plaza[0], pt[1] - m.plaza[1])})
    raw.sort(key=lambda g: (g["dir"], g["dist"]))
    cnt = {}
    for g in raw:
        cnt[g["dir"]] = cnt.get(g["dir"], 0) + 1
    seen = {}
    for g in raw:
        nm = S.NAME8[g["dir"]] + " gap"
        if cnt[g["dir"]] > 1:
            seen[g["dir"]] = seen.get(g["dir"], 0) + 1
            nm += " %d" % seen[g["dir"]]
        g["name"] = nm
    return raw


def encampment(karten):
    """The fort model of the first encampment tile found in the map dump (all cultures share the palisade), or None."""
    if karten in _MODELS:
        return _MODELS[karten]
    if F2.on():   # FORT2: every encampment tile of the map dump, the first with .alts (all distinct palisades)
        m = _MODELS[karten] = F2.encampments(karten)
        return m
    m = None
    for tile in FORT1_TILES:
        try:
            c = load_city(karten, tile)
        except Exception:  # noqa
            c = None
        if c is not None:
            m = FortModel(karten, tile, tile.split("/")[-1], city=c)
            break
    _MODELS[karten] = m
    return m


def _model(tac):
    gd = getattr(tac, "game_dir", None)
    if not gd:
        return None
    try:
        import twai_paths as P
        return encampment(P.data_path(gd, "twai_karten"))
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- detection

def judge(m, own, his):
    """(side of the own army in the fort battle "defender" | "attacker" | None, text) from positions (x, z)."""
    dz = m.zones.get(m.def_zone) if m.def_zone is not None else None
    az = [q for al, qs in m.zones.items() if al != m.def_zone for q in qs]
    if not dz or not az:
        return None, "no deployment zones in the encampment map"

    def share(pts, f):
        return sum(1 for p in pts if f(p)) / float(len(pts)) if pts else 0.0
    inn = m.inside_tol
    ind = lambda p: VIL.in_zone(p, dz, FORT1_ZONE_TOL_M)   # noqa: E731
    ina = lambda p: VIL.in_zone(p, az, FORT1_ZONE_TOL_M)   # noqa: E731
    o = (share(own, inn), share(own, ind), share(own, ina))
    h = (share(his, inn), share(his, ind), share(his, ina))
    txt = ("own %d units: %.0f %% inside the palisade, %.0f %% in the defender zone, %.0f %% in the attacker zone; "
           "his %d seen: %.0f %%, %.0f %%, %.0f %%" % ((len(own),) + tuple(100 * x for x in o) + (len(his),)
                                                    + tuple(100 * x for x in h)))
    if len(own) >= 2 and o[0] >= FORT1_IN_MIN and o[1] >= FORT1_ZONE_MIN and (not his or h[2] >= FORT1_ZONE_MIN):
        return "defender", txt
    # FORT1c fix 19.12. (owner game test 20261219_125341, Ariminium, his army in the fortify stance): at the decision only one
    # of his units was seen (the others hidden inside the palisade), so the fort was missed. With the whole own army in
    # the attacker zone and none of it inside, one seen defender inside is enough (FORT1C_ON).
    need = 1 if FORT1C_ON and len(own) >= 2 and o[0] == 0.0 else 2
    if len(his) >= need and h[0] >= FORT1_IN_MIN and h[1] >= FORT1_ZONE_MIN and o[2] >= FORT1_ZONE_MIN:
        return "attacker", txt
    return None, txt


def state(tac):
    s = tac.__dict__.get("_fort1")
    if s is None:
        s = tac.__dict__["_fort1"] = {"fort": None, "model": None, "news": False, "t_battle": None, "src": SRC,
                                      "place": "fort", "said": set(), "mine": set(), "mine_now": set(), "mode": None,
                                      "amode": None, "go": False, "t0": None, "through": {}, "open": False,
                                      "anchor_moved": False, "riders": {}, "aside": set()}
    return s


def _say(tac, s, key, text, log=None):
    if key not in s["said"]:
        s["said"].add(key)
        (log or tac.log)(text)


def _not_candidate(tac, b):
    if not b:
        return "no campaign data"
    if b.get("kind") != "field" or b.get("sally") or b.get("battle_type") in FORT1_NOT_TYPES:
        return "battle kind %s, type %s" % (b.get("kind"), b.get("battle_type"))
    if getattr(tac, "city", None) is not None:
        return "a city map"
    return None


def _placeholder(pts):
    if len(pts) < 2:
        return True
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    return max(xs) - min(xs) < FORT1_SPREAD_M and max(zs) - min(zs) < FORT1_SPREAD_M


def _label(side):
    lab = getattr(sys.modules.get("twai_tactics"), "BATTLE_LABEL", {}).get("fort", "FORT BATTLE")
    return "BATTLE TYPE %s: %s (fortify stance, seen in the deployment)" % (lab, {
        "defender": "you defend the fort, the player attacks", "attacker": "you attack the fort, the player defends"}[side])


def check(tac, st, log=None):
    """FORT1 check (Commander hook in the deployment and every tick, groups as a fallback): True on the tick the
    battle turns into a fort battle. Decides once; never raises."""
    if not FORT1_ON or not st or not st.get("units"):
        return False
    s = state(tac)
    if s["fort"] is not None:
        return False
    say = log or tac.log
    try:
        b = getattr(tac, "battle", None)
        if _not_candidate(tac, b):
            s["fort"] = False
            return False
        own = [VIL._pos(u) for u in st["units"] if u.get("side") == "A" and VIL._alive(u)]
        his = [VIL._pos(u) for u in st["units"] if u.get("side") == "E" and VIL._alive(u)
               and u.get("visible") is not False]
        late = False
        if st.get("phase") != "deploy":
            t0 = s["t_battle"] = s["t_battle"] if s["t_battle"] is not None else (st.get("tick") or 0)
            late = (st.get("tick") or 0) - t0 >= FORT1_DECIDE_S
        if len(own) >= 2 and _placeholder(own) and not late:   # a one-unit army is no placeholder
            return False
        m = s["model"] or _model(tac)
        if m is None or not m.gaps:
            s["fort"] = False
            if getattr(tac, "game_dir", None):   # tests without a game folder: silent
                say("FORT1: no encampment map in twai_karten, no fort check")
            return False
        side, txt = judge(m, own, his)
        if side is None and F2.on():   # FORT2: the other encampment tiles (another palisade layout)
            m, side, txt = F2.judge_alts(m, own, his, txt)
        if side is None:
            seen = all(u.get("visible") is not False for u in st["units"] if u.get("side") == "E")
            if late or (len(his) >= 2 and not _placeholder(his)) or (seen and len(his) == 1):
                s["fort"] = False
                say("FORT1: no fort battle (%s)" % txt)
            return False
        ai = b.get("ai")
        if ai in ("defender", "attacker") and ai != side:
            s["fort"] = False
            say("FORT1: the fort layout fits you as %s, but the campaign says %s: no fort battle (%s)" % (side, ai, txt))
            return False
        s["fort"], s["model"], s["news"] = side, m, True
        tac.battle = dict(b, fort=side, text=_label(side))
        say("FORT1: fort battle (fortify stance), you are the %s: %s; %d gaps: %s" % (side, txt, len(m.gaps), ", ".join(
            "%s (%d,%d) %d m" % (g["name"], round(g["pt"][0]), round(g["pt"][1]), round(g["width"])) for g in m.gaps)))
        say(tac.battle["text"])
        return True
    except Exception as ex:  # noqa
        s["fort"] = False
        say("FORT1 error: %s: %s (no fort check)" % (type(ex).__name__, ex))
        return False


def news(tac):
    """True once after the battle turned into a fort battle (the Commander reloads the prompt)."""
    s = tac.__dict__.get("_fort1")
    if s and s.get("news"):
        s["news"] = False
        return True
    return False


def waiting(tac):
    """True while the fort check of a candidate battle is undecided (the start plan in the deployment waits)."""
    if not FORT1_ON:
        return False
    s = tac.__dict__.get("_fort1")
    return (s is None or s["fort"] is None) and _not_candidate(tac, getattr(tac, "battle", None)) is None


def fort(tac):
    """"defender" | "attacker" in a fort battle, else None."""
    s = tac.__dict__.get("_fort1")
    return s["fort"] if FORT1_ON and s and s["fort"] in ("defender", "attacker") and s.get("model") else None


def prompt_kind(battle):
    """twai_startplan.build_system_prompt: "fort" for a fort battle, else twai_village.prompt_kind."""
    if FORT1_ON and (battle or {}).get("fort") in ("defender", "attacker"):
        return "fort"
    return VIL.prompt_kind(battle)


def start_lines(tac, st):
    """START PLAN DATA lines of a fort battle (twai_startplan.start_text)."""
    side = fort(tac)
    if side is None:
        return []
    m = state(tac)["model"]
    t = m.text().split("\n")
    if F2.on():   # FORT2: stay or go out, towers, breaches, sorties by the power ratio
        return t + [F2.play_text(tac, st, side)]
    t.append("FORT PLAY (engine, FORT1): " + (
        "your pikes, then hoplites and other heavy foot hold the gaps facing out, archers stand behind the walls, "
        "riders, chariots and elephants go out to harass him from the flanks and come back in through a free gap "
        "when threatened, the general stays at the centre." if side == "defender" else
        "the foot attacks the gaps (mass on all, quality through one), missiles shoot from behind the main gap, "
        "riders wait outside another gap for his rear."))
    return t


# ---------------------------------------------------------------- defence (owner 26.11.)

def _role(tac, u):
    return VIL._role(tac, u)


def archer(tac, u):
    """settlement.8: bows shoot over the palisade (missile type arrow in the unit data)."""
    try:
        return ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("type") == "arrow"
    except Exception:  # noqa
        return False


def outside_rider(tac, u):
    """Riders, chariots and elephants go out of the fort (never the general)."""
    if VIL._is_general(tac, u):
        return False
    return _role(tac, u) in LARGE or VIL._is_cav(tac, u)


def _javelin(tac, u):
    if _role(tac, u) != "missile_cav":
        return False
    a = u.get("ammo")
    try:
        return a is None or float(a) > 0
    except (TypeError, ValueError):
        return True


def _keep(tac, st, u):
    r = VIL._range(tac, u)
    return round(FORT1_KEEP_FRAC * r)


def gap_free(m, g, his):
    return all(_d(VIL._pos(e), g["pt"]) > FORT1_GAP_FREE_M for e in his)


def threat(tac, u, his, men0):
    """Why the rider u outside must come back in, or None."""
    if men0 and u.get("men", 0) < FORT1_LOW_SHARE * men0:
        return "under %.0f %% of its men" % (100 * FORT1_LOW_SHARE)
    pu = VIL._power(tac, u)
    for e in sorted(his, key=lambda e: _d(VIL._pos(e), VIL._pos(u))):
        d = _d(VIL._pos(e), VIL._pos(u))
        if d > FORT1_THREAT_M:
            break
        if (VIL._is_cav(tac, e) or _role(tac, e) in SPEAR_ROLES) and VIL._power(tac, e) >= FORT1_THREAT_K * pu:
            return "%s (%s) %.0f m" % (e["id"], _role(tac, e), d)
    return None


def flank_spots(m, his):
    """(left, right) flank spots outside the palisade, beside the fort as seen towards his mass."""
    hc = VIL._mean(VIL._pos(e) for e in his) or _add(m.plaza, (0.0, -1.0), 300.0)
    v = VIL._norm(*_sub(hc, m.plaza)) or (0.0, -1.0)
    lat = (v[1], -v[0])
    x0, x1, z0, z1 = m.rect
    half = getattr(m, "half", None) or max(x1 - x0, z1 - z0) / 2.0   # FORT2: half side of a turned palisade
    back = _add(m.plaza, v, -0.3 * half)
    return [_add(back, lat, k * (half + FORT1_OUT_M)) for k in (-1.0, 1.0)]


def _ride_ways(g, frm, spot, outward):
    """Waypoints through gap g: from inside out (round the screen on the end nearer spot), or from outside in."""
    way = min(g["ways"], key=lambda w: _d(w, spot if outward else frm))
    inside = _add(g["pt"], g["out"], -8.0)
    return [inside, g["pt"], way] if outward else [way, g["pt"], inside]


def _pop_ways(u, ways):
    p = VIL._pos(u)
    while ways and _d(p, ways[0]) < FORT1_WAY_M:
        ways.pop(0)
    return ways


def _SQ():
    return sys.modules.get("twai_vilsquare") or __import__("twai_vilsquare")


def _wait(tac, s, out, used, u, name, now, rpt, face):
    """FORT1f: a waiting rider or reserve unit: its sticky VIL4e ring slot round the reserve point rpt as a free single
    point (FORT1F_ON off: the old line on rpt itself)."""
    if not FORT1F_ON:
        return _move(tac, s, out, used, u, name, now, rpt, face)
    p = _SQ()._ring(s, s["model"], [], u["id"], centre=rpt)
    VIL._group(tac, s, out, used, u["id"], name, now, task="move", to=list(p), face=list(face),
               run=_d(VIL._pos(u), p) > 40.0, **_SQ()._fp(u["id"], p))


def _place(uid, p):
    """FORT1f: the move shape of a missile spot inside: a free single point (FORT1F_ON off: None, the old line)."""
    return _SQ()._fp(uid, p) if FORT1F_ON else None


def _move(tac, s, out, used, u, name, now, to, face, ways=None):
    g = {"task": "move", "to": list(to), "face": list(face), "shape": "line", "run": _d(VIL._pos(u), to) > 40.0}
    if ways:
        g["waypoints"] = [list(w) for w in ways]
    VIL._group(tac, s, out, used, u["id"], name, now, **g)


def _harass_target(tac, st, u, his, engaged, m):
    """Rear of an enemy at our gaps first, then his missiles and artillery without spear cover, within reach."""
    near = [e for e in his if not m.is_inside(*VIL._pos(e)) and _d(VIL._pos(e), m.plaza) <= FORT1_HARASS_M]
    a = [e for e in near if e["id"] in engaged]
    if a:
        return min(a, key=lambda e: _d(VIL._pos(e), VIL._pos(u))), "rear"
    spears = [e for e in his if _role(tac, e) in SPEAR_ROLES]
    mis = [e for e in near if _role(tac, e) in ("missile_inf", "javelin_inf", "artillery")
           and not any(_d(VIL._pos(x), VIL._pos(e)) <= FORT1_COVER_M for x in spears)]
    if F2.on():
        mis = F2.breach_first(tac, mis)   # FORT2: his fire missiles and artillery first (they can break the palisade)
    if mis:
        return min(mis, key=lambda e: _d(VIL._pos(e), VIL._pos(u))), "missiles"
    return None, None


def in_gap(g, e):
    """FORT1f: True when enemy e stands in gap g (at most FORT1F_GAP_DEPTH_M outside its line, at most FORT1F_GAP_SIDE_M
    beside the opening, any depth inside); FORT1F_FIGHT_ON off: always True (the old 30 m rule alone)."""
    if not FORT1F_FIGHT_ON:
        return True
    r = _sub(VIL._pos(e), g["pt"])
    return _dot(r, g["out"]) <= FORT1F_GAP_DEPTH_M and abs(_dot(r, g.get("lat") or (-g["out"][1], g["out"][0]))) <= (
        g.get("width") or 20.0) / 2.0 + FORT1F_GAP_SIDE_M


def _riders(tac, st, s, m, his, foes, riders, engaged, rpt, top, used, now):
    """Out through a free gap to the flank, harass, back in through a free gap when threatened, then stay in."""
    out = []
    spots = flank_spots(m, his)
    busy = {}
    for u in riders:
        uid, p = u["id"], VIL._pos(u)
        r = s["riders"].setdefault(uid, {"st": None, "gap": None, "spot": None, "ways": [],
                                         "men0": (getattr(tac, "init_men", None) or {}).get(uid) or u.get("men")})
        free_gaps = [g for g in m.gaps if gap_free(m, g, his)]
        if r["st"] is None and not his:   # no enemy known yet: no flank side to pick, wait inside
            _wait(tac, s, out, used, u, "riders %s" % uid, now, rpt, top["pt"])
            continue
        if r["st"] is None:
            if not m.inside_tol(p, 0.0):
                r["st"], r["spot"] = "harass", min(spots, key=lambda q: _d(q, p))
            else:
                spot = min(spots, key=lambda q: _d(q, p))
                g = min(free_gaps, key=lambda g: _d(g["ways"][0], spot)) if free_gaps else None
                if g is None:
                    r["st"] = "in"
                else:
                    r.update(st="out", gap=g["name"], spot=spot, ways=_ride_ways(g, p, spot, True))
                    tac.log("FORT1: %s rides out through the %s to the flank (%d, %d)" % (
                        uid, g["name"], round(spot[0]), round(spot[1])))
        gl = {g["name"]: g for g in m.gaps}
        if r["st"] == "out":
            g = gl.get(r["gap"])
            if g is not None and not m.inside_tol(p, 0.0) and _d(p, g["pt"]) > FORT1_PASSED_M:
                r["st"], r["ways"] = "harass", []
                tac.log("FORT1: %s is out, harasses from the flank" % uid)
            elif g is None or (not gap_free(m, g, his) and m.inside_tol(p, 0.0)):
                r["st"] = "in"
                tac.log("FORT1: %s stays inside (the %s is no longer free)" % (uid, r["gap"]))
        if r["st"] == "harass":
            why = threat(tac, u, his, r["men0"]) or (F2.force_back(r) if F2.on() else None)   # FORT2: the general
            if why:
                g = min(free_gaps, key=lambda g: _d(g["pt"], p)) if free_gaps else None
                if g is not None:
                    r.update(st="back", gap=g["name"], ways=_ride_ways(g, p, p, False))
                    tac.log("FORT1: %s comes back in through the %s (%s)" % (uid, g["name"], why))
                elif "noway" + uid not in s["said"]:
                    s["said"].add("noway" + uid)
                    tac.log("FORT1: %s threatened (%s) but no gap is free, it stays out" % (uid, why))
        if r["st"] == "back":
            g = gl.get(r["gap"])
            if g is not None and m.inside_tol(p, -5.0) and _d(p, g["pt"]) > 15.0:
                r["st"], r["ways"] = "in", []
                tac.log("FORT1: %s is back inside" % uid)
            elif g is not None and not gap_free(m, g, his) and _d(p, g["pt"]) > 30.0:
                alt = [x for x in m.gaps if gap_free(m, x, his)]
                if alt:
                    g = min(alt, key=lambda x: _d(x["pt"], p))
                    r.update(gap=g["name"], ways=_ride_ways(g, p, p, False))
        st_ = r["st"]
        if st_ in ("out", "back"):
            g = gl[r["gap"]]
            if _d(p, g["pt"]) <= FORT1_CLEAR_M + 40.0:
                busy[g["name"]] = uid
            ways = _pop_ways(u, r["ways"])
            dest = r["spot"] if st_ == "out" else _add(g["pt"], g["out"], -30.0)
            _move(tac, s, out, used, u, "%s %s %s" % ("out" if st_ == "out" else "back in", g["name"], uid), now,
                  dest, _add(dest, g["out"], 60.0 if st_ == "out" else -60.0), ways)
        elif st_ == "harass":
            e, why = _harass_target(tac, st, u, his, engaged, m)
            if e is not None:
                g = {"task": "attack", "target": e["id"], "on_target_lost": "halt", "run": True}
                if _javelin(tac, u):
                    g["keep_range_m"] = _keep(tac, st, u)
                elif why == "rear":
                    g["attack_from"] = "rear"
                VIL._group(tac, s, out, used, uid, "harass %s on %s" % (uid, e["id"]), now, **g)
            else:
                hc = VIL._mean(VIL._pos(x) for x in his) or m.plaza
                _move(tac, s, out, used, u, "flank %s" % uid, now, r["spot"], hc)
        else:   # inside: a reserve rider as in a village (rear of what broke in, else wait)
            inside = [e for e in foes if m.is_inside(*VIL._pos(e))]
            e = VIL._nearest(u, inside)
            if e is not None:
                VIL._group(tac, s, out, used, uid, "riders %s on %s" % (uid, e["id"]), now, task="attack",
                           target=e["id"], on_target_lost="halt", attack_from="rear")
            else:
                _wait(tac, s, out, used, u, "riders %s" % uid, now, rpt, top["pt"])
    return out, busy


def _archer_spots(m, sides, n):
    """n places FORT1_ARCHER_IN_M behind the walls of the given sides (round robin), off the gaps."""
    places = []
    for sd in sides:
        a, b = sd["a"], sd["b"]
        L = _d(a, b)
        dv = VIL._norm(*_sub(b, a))
        gaps = [g for g in m.gaps if g["side"] == sd["name"]]
        cand = []
        k = 0
        while len(cand) < n and k < 20:
            for sign in ((0,) if k == 0 else (1, -1)):
                t = L / 2.0 + sign * k * FORT1_ARCHER_STEP_M
                if 10.0 <= t <= L - 10.0:
                    p = _add(_add(a, dv, t), sd["out"], -FORT1_ARCHER_IN_M)
                    if all(_d(p, g["pt"]) > FORT1_ARCHER_GAP_M + FORT1_ARCHER_IN_M for g in gaps):
                        cand.append((p, sd))
            k += 1
        places.append(cand)
    out = []
    i = 0
    while len(out) < n and any(places):
        c = places[i % len(places)]
        if c:
            out.append(c.pop(0))
        i += 1
    return out


def _side_threat(tac, his, sd):
    return sum(VIL._power(tac, e) / max(30.0, _d(VIL._pos(e), sd["mid"])) for e in his
               if _dot(_sub(VIL._pos(e), sd["mid"]), sd["out"]) > 0)


def _defend(tac, st, s, m, foes, used, now):
    his = VIL._his(st)
    if F2.on() and F2.field_out(tac, st, s, m):   # FORT2: more mass than quality: field battle in front
        return []
    out = []
    free = VIL._free(tac, st, used, now, SRC)
    ranked, plan, rest = VIL._holder_plan(tac, st, s, m, free)
    cm = VIL._contact()
    if "plan" not in s["said"]:
        ok, why = VIL.hold_check(tac, st, m.gaps, [u for v in plan.values() for u in v])
        _say(tac, s, "plan", "FORT1: fort defence (owner 26.11.): hold the gaps; hold check %s (%s); gap holders %s" % (
            "yes" if ok else "no", why, "; ".join("%s %d m: %s" % (g["name"], round(g["width"]), ", ".join(
                "%s (%s)" % (u["id"], VIL.HOLDER_WORD[VIL.holder_rank(tac, u)]) for u in plan[g["name"]]) or "open")
                for g in ranked)))
    if not ranked:
        return out
    top = ranked[0]
    rpt = _add(m.plaza, _sub(top["pt"], m.plaza), VIL.VIL1_RESERVE_SHARE)
    planned = {u["id"] for v in plan.values() for u in v}
    pool = [u for u in rest + [u for u in free if u["id"] not in planned and VIL.holder_rank(tac, u) is None]
            if u["id"] not in used and u["id"] not in planned]
    engaged = set()
    for name, us in plan.items():
        for u in us:
            for e in foes:
                if _d(VIL._pos(e), VIL._pos(u)) < cm * 1.4:
                    engaged.add(e["id"])
    riders = [u for u in pool if outside_rider(tac, u)]
    if F2.on():   # FORT2: the rider power ratio gates every sortie, the general may ride along, riders go out again
        riders = F2.riders(tac, st, s, m, his, riders, pool, now)
    rgroups, busy = _riders(tac, st, s, m, his, foes, riders, engaged, rpt, top, used, now)
    by = {g["name"]: g for g in ranked}
    fighting = {}
    for name, us in plan.items():
        g = by[name]
        face = _add(g["pt"], g["out"], 60.0)
        aside = name in busy and gap_free(m, g, his)
        for k, u in enumerate(us):
            spot = _add(g["pt"], g["out"], -(FORT1_HOLD_IN_M + k * FORT1_SECOND_M))
            if aside:
                spot = _add(_add(g["pt"], g["out"], -12.0), g["lat"], (1 if k % 2 == 0 else -1) *
                            (g["width"] / 2.0 + FORT1_ASIDE_M))
                if (u["id"], busy[name]) not in s["aside"]:
                    s["aside"].add((u["id"], busy[name]))
                    tac.log("FORT1: %s makes way in the %s for %s" % (u["id"], name, busy[name]))
            e = next((e for e in foes if _d(VIL._pos(e), VIL._pos(u)) < cm * 1.4
                      and _d(VIL._pos(e), g["pt"]) <= VIL.VIL1_FIGHT_M and in_gap(g, e)), None)
            if e is not None:
                fighting.setdefault(name, []).append(e)
                VIL._group(tac, s, out, used, u["id"], "hold %s %s fight" % (name, u["id"]), now, task="attack",
                           target=e["id"], on_target_lost="halt")
            else:
                gd = {"task": "move", "to": list(spot), "face": list(face), "shape": "line",
                      "run": _d(VIL._pos(u), spot) > 60.0}
                if k == 0 and not aside and g["width"] > 4.0:
                    gd["width"] = round(g["width"], 1)   # the first holder fills the opening
                VIL._group(tac, s, out, used, u["id"], "hold %s %s" % (name, u["id"]), now, **gd)
    out += rgroups
    left = [u for u in pool if u["id"] not in used]
    arch = [u for u in left if _role(tac, u) in VIL.MISSILE_FOOT and archer(tac, u)]
    if arch and F2.on():   # FORT2: archers hold the most threatened corner tower areas first
        arch = F2.tower_archers(tac, st, s, m, his, foes, arch, used, out, now)
    if arch:
        sides = sorted(m.sides, key=lambda sd: -_side_threat(tac, his, sd))[:2]
        for u, (spot, sd) in zip(arch, _archer_spots(m, sides, len(arch))):
            VIL._shoot_or_stand(tac, s, out, used, u, spot, _add(spot, sd["out"], 60.0), foes,
                                "archers %s %s" % (sd["name"], u["id"]), now, place=_place(u["id"], spot))
    inside = [e for e in foes if m.is_inside(*VIL._pos(e)) and min(_d(VIL._pos(e), g["pt"]) for g in m.gaps)
              > VIL.VIL1_FIGHT_M]
    helped, mi = set(), 0
    for u in [u for u in left if u["id"] not in used]:
        r = _role(tac, u)
        if VIL._is_general(tac, u):
            gpt = GA.step_at(tac, st, u, foes, GA.ring_keep(m.plaza, [x["pt"] for x in m.gaps], inside=m.is_inside)) \
                or m.plaza   # GA3s: he steps up for rally or inspire, inside the fort, then back to the plaza
            VIL._group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move", to=list(gpt),
                       face=list(top["pt"]), run=_d(VIL._pos(u), gpt) > 80.0,
                       **(_place(u["id"], gpt) or {"shape": "line"}))
        elif r in VIL.MISSILE_FOOT:
            g = ranked[min(mi % 2, len(ranked) - 1)]
            spot = _add(_add(g["pt"], g["out"], -(FORT1_HOLD_IN_M + FORT1_SECOND_M + 10.0)), g["lat"],
                        (mi // 2) * 15.0)
            mi += 1
            VIL._shoot_or_stand(tac, s, out, used, u, spot, _add(g["pt"], g["out"], 60.0), foes,
                                "missiles %s %s" % (g["name"], u["id"]), now, place=_place(u["id"], spot))
        elif r != "artillery":
            e = VIL._nearest(u, inside)
            if e is None:
                for name, es in fighting.items():
                    if name not in helped and sum(STR1M.ratio_power(tac, x) for x in es) > sum(STR1M.ratio_power(tac, x) for x in plan[name]):
                        helped.add(name)
                        e = min(es, key=lambda x: _d(VIL._pos(x), VIL._pos(u)))
                        break
            if e is not None:
                VIL._group(tac, s, out, used, u["id"], "reserve %s on %s" % (u["id"], e["id"]), now, task="attack",
                           target=e["id"], on_target_lost="halt")
            else:
                _wait(tac, s, out, used, u, "reserve %s" % u["id"], now, rpt, top["pt"])
    return out


# ---------------------------------------------------------------- hook

def groups(tac, st, foes, used):
    """Tactician.step hook (after PT1, before DD1, DW1 and VIL1): FORT1 groups; their units join used."""
    if not FORT1_ON:
        return []
    s = state(tac)
    if s["fort"] is None:
        check(tac, st)
    if fort(tac) is None:
        return []
    st["fort1"] = True   # PA1T (owner 19.12.): a fort tick, own units out of melee are walked through (twai_patharound)
    s["mine_now"] = set()
    out = []
    used0 = set(used)
    try:
        m = s["model"]
        if st.get("phase") != "deploy" and m.gaps and (foes or s["fort"] == "defender"):   # the fort is held unseen too
            now = st.get("tick") or 0
            if F2.on():   # FORT2: tower holders, who can break the palisade, attack staging out of tower range
                F2.towers_update(tac, st, s, m)
                F2.breach_log(tac, st, s)
                if s["fort"] == "attacker":
                    F2.attack_prep(tac, st, s, m)
            if s["fort"] == "defender":
                out = _defend(tac, st, s, m, foes, used, now)
                if F2.on():   # FORT2b: a lost tower area is retaken when stronger there (any unit kind)
                    out = F2.defend_post(tac, st, s, m, out, foes, now)
            else:
                out = VIL._attack(tac, st, s, m, foes, used, now)
                if F2.on():
                    out = F2.attack_post(tac, st, s, m, out, foes, now)
    except Exception as ex:  # noqa
        out = []
        used.intersection_update(used0)
        tac.log("FORT1 error: %s: %s (the engine leads this tick)" % (type(ex).__name__, ex))
    VIL._release_old(tac, s)
    return out


def local_plan(tac, st):
    """Level easy start plan of a fort battle in Claude's answer format, or None (no fort battle)."""
    side = fort(tac)
    if side is None:
        return None
    own, his = tac.own(st), VIL._his(st)
    if not own or not his:
        return None
    m = state(tac)["model"]
    hc = VIL._mean(VIL._pos(e) for e in his)
    if side == "defender" and F2.on() and F2.local_out(tac, st, m):   # FORT2: mass goes out
        return F2.local_out(tac, st, m)
    if side == "defender":
        return {"intent": "Local plan (fort, FORT1): hold the palisade gaps with pikes, then hoplites and other heavy "
                          "foot, archers behind the walls, riders and elephants out on the flanks to harass, back in "
                          "through a free gap when threatened; the general at the centre; no march out (owner 26.11.).",
                "keep_plan": False, "posture": "defend", "anchor": [m.plaza[0], m.plaza[1]], "face": [hc[0], hc[1]],
                "min_reserve": 1}
    oc = VIL._mean(VIL._pos(u) for u in own)
    v = VIL._norm(*_sub(oc, m.plaza))
    ap = _add(m.plaza, v, (m.ring_r or 100.0) + VIL.VIL1_STAGE_M + 40.0)
    mode = VIL.attack_mode(tac, st, state(tac))
    return {"intent": "Local plan (fort, FORT1): attack the fort by %s: %s, round the screen walls, then fight through "
                      "to the centre." % (mode, "mass on all gaps at once" if mode == "mass" else "quality through one gap"),
            "keep_plan": False, "posture": "attack", "anchor": [ap[0], ap[1]], "face": [m.plaza[0], m.plaza[1]],
            "min_reserve": 0}
