"""twai_seaport.py - SEA fix / LND1 fix 12.12. (log prefix "SEA port:"): port mode. A port battle is a city or settlement
battle (kind siege or settlement) in which ships of both sides take part. Owner rule 12.12.: the ships fight, the land units
land and fight as in any city or settlement battle; a port battle never counts as a sea battle.

Who leads what (one owner per ship, so two orders never fight over the same hull):
  1. NV (twai_naval2) leads a TWAI ship that has no landing job, or that waits in the LND1a queue while the fight is on.
  2. LND1 (twai_landing, twai_landatt, Tactician.ship_handover) leads every ship with a landing job (stage sail, self, game,
     land, done). While the fight is on LND1 starts no new job: the landing waits.
  3. The land units are never touched here.

Attacker (the ai side attacks, TWAI ships carry the landing):
  - an enemy ship that is not routing lies within PORT_CLEAR_M of a harbour landing spot or of one of our ships: the fight
    is on, the landing waits, NV leads our ships (naval.2 always attack, naval.3 ram first, boarding is the game's);
  - no such ship: LND1 lands as before (harbour only, as many as possible at once, then gather);
  - our fleet clearly weaker (ratio below PORT_ATT_WEAK, sticky): no fight, LND1 lands at once at the free harbour spot
    farthest from the enemy ships (a troop is safer on land than in a lost sea fight).
Defender (TWAI has ships at its own port, the enemy too): the choice "attacks" or "holds", re-checked every PORT_RECHECK_S
  and switched only when the new choice held for PORT_SWITCH_S:
  - attacks (naval.2 and naval.3 as in a sea battle) when our fleet is stronger: more ram-capable ships than he, or our
    boarding strength at least PORT_BOARD_K times his;
  - holds otherwise: SEA fix 13.12. (owner, switch SEA_DEF_LAND_ON): the ships do not hold at sea, LND1 lands them (harbour
    beach near the own army, way C, rule B; war ships too, the units aboard land) and NV does not lead them. Rule B's R2
    (main force on water, he has ships) stays: the war ships fight, the transports land far. Switch off: the ships stay near
    the harbour landing spots (centroid) and attack only an enemy ship within PORT_HOLD_R of that point.
A harbour landing spot with an enemy ship within PORT_BLOCK_M is not free.
Fleet strength comes from the ships file (twai_ships_<SET>.json): ram weight by category from its `ramming` table, hp share
= men alive over the crew size, boarding = tac.power of the ship unit (STR1, crew stats from the db; else men x crew melee). Cost is not used.
Switch SEA_PORT_ON (False: kind naval for the naval flag, no port mode, as before). Pure functions plus a small state on
the tactician (`_sea_port`); no import of twai_tactics.
"""
import math
import sys

SEA_PORT_ON = True   # SEA fix 12.12.: port mode (False = as before: a port battle with the naval flag stays kind naval)
SEA_DEF_LAND_ON = True   # SEA fix 13.12. (owner): a weaker port defender (mode holds) lands its ships (LND1 way C), NV does not hold them at sea

# TWAI tuning values (guess = the owner confirms them after his game test)
PORT_CLEAR_M = 400.0     # guess: an enemy ship this close to a harbour landing spot or to our ships = the fight is on
PORT_ATT_WEAK = 0.6      # guess: our fleet ratio below this = weak: no fight, land at once at the safest spot
PORT_BOARD_K = 1.2       # guess: defender attacks when our boarding strength is at least this times his
PORT_HOLD_R = 150.0      # guess: a holding defender attacks enemy ships within this distance of the hold point
PORT_BLOCK_M = 30.0      # guess: an enemy ship this close blocks a harbour landing spot
PORT_RECHECK_S = 5       # defender choice is looked at this often (owner 12.12.)
PORT_SWITCH_S = 10       # ... and switches when the new choice held this long (owner 12.12.)
PORT_HOLD_SPREAD_M = 30.0   # guess: holding ships stand this far apart around the hold point
PORT_RAM_SHARE = 0.5     # guess: share of the ram strength in the fleet ratio
PORT_BOARD_SHARE = 0.5   # guess: share of the boarding strength in the fleet ratio
RAM_W_FALLBACK = {"light_ship": 1.0, "medium_ship": 1.5, "heavy_ship": 2.0}   # guess: without a usable ramming table
LANDING_STAGES = ("sail", "self", "game", "land", "done")   # LND1 owns a ship in these stages

PORT_KINDS = ("siege", "settlement")


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def kind_of(tac):
    return (getattr(tac, "battle", None) or {}).get("kind")


def side_ships(st, side):
    """Ships of a side that are afloat and not routing (visible is not False for the enemy)."""
    return [u for u in st["units"] if u.get("side") == side and u.get("kind") == "ship" and (u.get("men") or 0) > 0
            and not u.get("routing") and (side == "A" or u.get("visible") is not False)]


def port_battle(tac, st):
    """Port mode: kind siege or settlement, TWAI ships afloat and enemy ships that are not routing."""
    if not SEA_PORT_ON or kind_of(tac) not in PORT_KINDS:
        return False
    return bool(side_ships(st, "A")) and bool(side_ships(st, "E"))


# --- fleet strength from the ships file
def ram_weights(table_all):
    """{category: weight} from the `ramming` table of the ships file (damage of a category against its own category,
    normalised to light), else RAM_W_FALLBACK."""
    r = (table_all or {}).get("ramming") or {}
    try:
        base = float(r["light_ship"]["light_ship"])
        w = {c: float(r[c][c]) / base for c in ("light_ship", "medium_ship", "heavy_ship")}
        if base > 0 and all(v > 0 for v in w.values()):
            return w
    except (KeyError, TypeError, ValueError, ZeroDivisionError):   # ATT-SEA: MK1212 ramming table all 0 (crash)
        pass
    return dict(RAM_W_FALLBACK)


def ship_value(tac, u, table_all):
    """(can_ram, ram strength, boarding strength) of one ship unit. Ram strength = category weight x hp share (men alive
    over the larger of the first seen men and the crew size); boarding = tac.power (STR1: the crew's stats from the db x men x
    fatigue x morale), else men x (melee attack + melee defence) of the crew."""
    ships = (table_all or {}).get("ships") or {}
    row = ships.get(u.get("type"))
    men = float(u.get("men") or 0)
    try:   # STR1 (owner 07.12.): the crew's stats x men x fatigue x morale, the same power every other module uses
        pw = float(tac.power(u))
    except Exception:  # noqa: BLE001
        pw = 0.0
    first = (getattr(tac, "init_men", None) or {}).get(u.get("id"), 0)
    if row is not None:
        crew = row.get("crew") or {}
        full = max(men, float(first or 0), float(crew.get("men") or 0), 1.0)
        ma, md = float(crew.get("melee_attack") or 0), float(crew.get("melee_defence") or 0)
        can = bool(row.get("can_ram", True)) and row.get("class") != "shp_trn"
        w = ram_weights(table_all).get(row.get("category"), RAM_W_FALLBACK["medium_ship"])
        return can, (w * min(1.0, men / full) if can else 0.0), (pw if pw > 0.0 else men * (ma + md))
    d = {}
    try:
        d = tac.db.get(u.get("type")) or {}
    except Exception:  # noqa: BLE001
        d = {}
    return False, 0.0, (pw if pw > 0.0 else men * (float(d.get("melee_attack") or 0) + float(d.get("melee_defence") or 0)))


def fleet(tac, ships, table_all):
    """{"n": ships, "n_ram": ram-capable ships, "ram": ram strength, "board": boarding strength}."""
    out = {"n": 0, "n_ram": 0, "ram": 0.0, "board": 0.0}
    for u in ships:
        can, r, b = ship_value(tac, u, table_all)
        out["n"] += 1
        out["n_ram"] += 1 if can else 0
        out["ram"] += r
        out["board"] += b
    return out


def ratio(ours, theirs):
    """Our fleet over his: each part (ram, boarding) as our share of both sides, then the weighted shares divided."""
    a = e = 0.0
    for k, w in (("ram", PORT_RAM_SHARE), ("board", PORT_BOARD_SHARE)):
        t = ours[k] + theirs[k]
        if t > 0:
            a += w * ours[k] / t
            e += w * theirs[k] / t
    if e <= 0.0:
        return 99.0 if a > 0.0 else 1.0
    return a / e


def defender_stronger(ours, theirs):
    """(stronger, why): more ram-capable ships than he, or boarding strength at least PORT_BOARD_K times his."""
    a = ours["n_ram"] > theirs["n_ram"]
    b = ours["board"] > 0.0 and ours["board"] >= PORT_BOARD_K * theirs["board"]
    return a or b, "ram %d vs %d, board %.0f vs %.0f" % (ours["n_ram"], theirs["n_ram"], ours["board"], theirs["board"])


# --- state
def state(tac):
    s = tac.__dict__.get("_sea_port")
    if s is None:
        s = tac._sea_port = {"tick": None, "port": False, "role": None, "fight": False, "weak": False, "ratio": None,
                             "mode": None, "cand": None, "cand_since": None, "check": None, "hold": None, "home": None,
                             "spots_t": None, "said": {}, "trn": None, "rb2": False}
    return s


def _say(tac, s, key, text):
    if s["said"].get(key) != text:
        s["said"][key] = text
        tac.log("SEA port: " + text)


def spots(tac, s, now):
    """Harbour landing places (x, z) of the settlement model: twai_landatt's type 19 samples, [] when not known yet.
    Looked up again at most every 30 s."""
    if s.get("spots") and s["spots"]:
        return s["spots"]
    if s["spots_t"] is not None and now - s["spots_t"] < 30:
        return []
    s["spots_t"] = now
    try:
        import twai_landatt as LA
        import twai_mapgate as MG
        la = LA.state(tac)
        if la.get("slots") is None:
            walled = bool(tac.siege_att() or tac.siege_def())
            m = tac.city if walled else MG.confirmed_model(tac, "SEA port")   # VIL1 fix 15.12.: twai_mapgate
            if m is None:
                return []
            la["slots"], la["apps"] = LA._slots(tac, m, walled)
        s["spots"] = [tuple(sl["q"]) for sl in la["slots"]]
    except Exception:  # noqa: BLE001
        s["spots"] = []
    return s["spots"]


def hold_point(tac, s, own, spot_list):
    """The hold point of a holding defender: centroid of the harbour landing spots, else where our ships first stood."""
    if spot_list:
        return (sum(p[0] for p in spot_list) / len(spot_list), sum(p[1] for p in spot_list) / len(spot_list))
    if s["home"] is None and own:
        s["home"] = (sum(u["x"] for u in own) / len(own), sum(u["z"] for u in own) / len(own))
    return s["home"]


def update(tac, st, table_all, is_trn=None):
    """One call per tick before the tactician (Commander.tick). Decides fight / weak (attacker) or attacks / holds
    (defender) and stores it on the tactician for the landing code. Returns the state."""
    s = state(tac)
    now = st["tick"]
    s["tick"], s["port"], s["fight"], s["rb2"] = now, False, False, False
    if not port_battle(tac, st):
        return s
    own, foes = side_ships(st, "A"), side_ships(st, "E")
    s["port"] = True
    s["role"] = (getattr(tac, "battle", None) or {}).get("ai")
    mine, his = fleet(tac, own, table_all), fleet(tac, foes, table_all)
    s["ratio"] = ratio(mine, his)
    sp = spots(tac, s, now)
    if s["role"] == "attacker":
        if not s["weak"] and s["ratio"] < PORT_ATT_WEAK:
            s["weak"] = True   # sticky (as the give-up verdicts): a lost fleet does not come back by a lucky second
            _say(tac, s, "weak", "attacker fleet weak (ratio %.2f below %.2f, ram %d vs %d, board %.0f vs %.0f): no fight, "
                 "the landing goes at once at the free harbour spot farthest from the enemy ships" % (
                     s["ratio"], PORT_ATT_WEAK, mine["n_ram"], his["n_ram"], mine["board"], his["board"]))
        near = [e for e in foes if any(_d(_p(e), _p(u)) <= PORT_CLEAR_M for u in own)
                or any(_d(_p(e), q) <= PORT_CLEAR_M for q in sp)]
        s["fight"] = bool(near) and not s["weak"]
        _say(tac, s, "fight", ("attacker fights first: %d enemy ships within %.0f m of the harbour or our ships (ratio %.2f), "
                               "the landing waits" % (len(near), PORT_CLEAR_M, s["ratio"])) if s["fight"] else (
            "attacker lands" if not s["weak"] else "attacker lands (weak)"))
    elif s["role"] == "defender":
        s["fight"] = True   # our ships are NV's (attack or hold): no landing job for them
        s["hold"] = hold_point(tac, s, own, sp)
        if s["check"] is None or now - s["check"] >= PORT_RECHECK_S:
            s["check"] = now
            strong, why = defender_stronger(mine, his)
            cand = "attacks" if strong else "holds"
            if s["mode"] is None:
                s["mode"], s["cand"] = cand, cand
                _say(tac, s, "mode", "defender %s (%s)" % (cand, why))
            elif cand == s["mode"]:
                s["cand"], s["cand_since"] = cand, None
            else:
                if s["cand"] != cand or s["cand_since"] is None:
                    s["cand"], s["cand_since"] = cand, now
                if now - s["cand_since"] >= PORT_SWITCH_S:
                    s["mode"], s["cand_since"] = cand, None
                    _say(tac, s, "mode", "defender %s (%s)" % (cand, why))
    if is_trn is not None:   # LND1 fix 13.12. rule B (R2): main force on water and he has ships: war ships fight, transports land far
        try:
            s["trn"] = {u["id"] for u in own if is_trn(u)}
            import twai_landing as LND
            s["rb2"] = LND.rb_mode(tac, st)["mode"] == "r2"
            if s["rb2"] and len(s["trn"]) < len(own):
                s["fight"] = True   # at least one war ship: NV leads it (also when no enemy ship is near yet)
        except Exception:  # noqa: BLE001
            s["rb2"] = False
    if SEA_DEF_LAND_ON and s["role"] == "defender" and s["mode"] == "holds" and not s["rb2"]:
        s["fight"] = False   # SEA fix 13.12.: a weaker defender does not hold at sea: LND1 lands the ships (R2 stays: the main force is on water)
        if "defland" not in s["said"]:
            _say(tac, s, "defland", "defender is weaker: the ships land (%d ships)" % len(own))
    return s


def rb2(tac, st):
    """LND1 fix 13.12. rule B, R2 this tick: the war ships fight (NV), the transports land far from his ships."""
    s = fresh(tac, st)
    return bool(s and s.get("rb2"))


def fresh(tac, st):
    s = tac.__dict__.get("_sea_port")
    return s if s is not None and s["port"] and s["tick"] == st.get("tick") else None


def fight_on(tac, st):
    """True while LND1 must not start a new landing job (the ships fight, or the defender's ships are NV's)."""
    s = fresh(tac, st)
    return bool(s and s["fight"])


def weak(tac, st):
    s = fresh(tac, st)
    return bool(s and s["weak"] and s["role"] == "attacker")


def land_far(tac, st):
    """A weak attacker fleet or rule B's R2: the landing goes at once at the free harbour spot farthest from the enemy ships."""
    return weak(tac, st) or rb2(tac, st)


def led_ids(tac, st):
    """The own ships NV leads this tick (call after the tactician stepped: the jobs are final)."""
    s = fresh(tac, st)
    lnd = sys.modules.get("twai_landing")   # owner 13.12.: after a final rule B abort the war ships fight his ships
    gave = lnd.rb_fighters(tac, st, (s or {}).get("trn")) if lnd is not None and s is not None and st.get("phase") != "deploy" else set()
    if s is None or s["weak"] and s["role"] == "attacker" or not s["fight"] or st.get("phase") == "deploy":
        return gave   # (no ship order in the deployment phase)
    out = set()
    trn = s.get("trn") or set()
    for u in side_ships(st, "A"):
        j = (getattr(tac, "ship_hand", None) or {}).get(u["id"])
        if s.get("rb2") and u["id"] not in trn:   # LND1 fix 13.12. R2: a war ship is NV's, unless the planner has it
            if not (j is not None and (j.get("own") or {}).get("step") == "planner"):
                out.add(u["id"])
        elif j is None or (j.get("stage") == "queue" and s["role"] == "attacker" and not (s.get("rb2") and u["id"] in trn)):
            out.add(u["id"])
    return out | gave


def enemy_ships(st):
    return side_ships(st, "E") if SEA_PORT_ON else []


def blocked(foes, q):
    """A harbour landing spot is blocked by an enemy ship within PORT_BLOCK_M."""
    return any(_d(_p(e), q) <= PORT_BLOCK_M for e in foes)


def far_first(free, foes):
    """Free landing places, the one farthest from the enemy ships first (weak attacker)."""
    if not foes:
        return free
    return sorted(free, key=lambda sl: (-min(_d(_p(e), sl["q"]) for e in foes), sl["i"]))
