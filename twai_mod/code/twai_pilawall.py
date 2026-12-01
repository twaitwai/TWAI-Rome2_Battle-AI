"""twai_pilawall.py - PW1: pila infantry does not throw at the wall (siege attack).

The owner's game test 2026-11-16 (session 20261116_175936): own melee foot with a thrown precursor weapon (pila,
javelins of legionaries) throws at enemies on the wall from the ground and only hits the wall.

Rule (siege attack only, called from Tactician.siege_attack_finish behind PILAWALL_ON):
- Eligible: own foot unit, state kind "inf", db category inf_* but not inf_ranged, db role not a missile, cavalry,
  elephant, chariot or artillery role, db missile range > 0 and missile ammo > 0, state ammo not 0. Foot generals
  with pila count as well. Real missile units (kind "ranged", role missile_inf / javelin_inf) are never touched.
- Fire at will OFF: the unit stands on the ground outside the city and every visible enemy within its missile range
  (db range plus PW_MARGIN_M) stands on the wall (tac.foe_on_wall).
- Fire at will ON: the unit is on the wall (SiegeAttack.is_up or tac.elevated) or inside the city, or an enemy not on
  the wall is within that range, or the siege attack reached phase "city", or the unit died.
- No enemy within range at all: the last state stays.
- A line goes out only on a change of the wanted state; a held OFF is repeated every PW_REPEAT_S as a safety.
  The start state of every unit is ON (game default), so nothing is sent at the battle start.
- Units the game AI keeps (tac.hands_off) get no line. Without the bridge call "fire" (tac.cap) nothing is sent.
Log lines start with "Siege attack: PW1:" and come only on a change.
The module never imports twai_tactics (no cycle)."""
import math

PILAWALL_ON = True       # PW1 switch, default OFF until the owner's game test (G-PW1)
PW_MARGIN_M = 15.0       # extra metres on top of the unit's missile range for the enemy check
PW_REPEAT_S = 30         # a held fire at will OFF is sent again after this many seconds (safety, never every tick)
PW_END_PHASES = ("city",)   # siege attack phases in which every unit gets fire at will back

NO_ROLES = ("missile_inf", "missile_cav", "javelin_inf", "artillery", "shock_cav", "melee_cav", "chariot", "elephant")


def _dist(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def pila_range(tac, u):
    """Missile range in m of a melee foot unit with a thrown weapon, None when the unit is not eligible."""
    if u.get("side") != "A" or u.get("kind") != "inf":
        return None
    d = tac.db.get(u.get("type")) or {}
    cat = d.get("category") or ""
    if not cat.startswith("inf") or cat == "inf_ranged":
        return None
    if d.get("role") in NO_ROLES:
        return None
    m = d.get("missile") or {}
    rng, ammo = m.get("range") or 0, m.get("ammo") or 0
    if rng <= 0 or ammo <= 0:
        return None
    if u.get("ammo") is not None and u.get("ammo") <= 0:
        return None
    return float(rng)


class PilaWall:
    def __init__(self):
        self.state = {}     # uid -> dict(want "on"|"off", t tick of the last line)
        self.told = False   # no bridge call "fire": logged once

    def unit_up(self, tac, u, now):
        sa = getattr(tac, "siege_attack", None)
        if sa is not None and hasattr(sa, "is_up") and sa.is_up(u, now):
            return True
        return tac.elevated(u) is True

    def wanted(self, tac, u, rng, foes, now, phase):
        """'on', 'off' or None (keep), with the reason for the log."""
        if phase in PW_END_PHASES:
            return "on", "siege attack phase %s" % phase
        if self.unit_up(tac, u, now):
            return "on", "on the wall"
        c = getattr(tac, "city", None)
        if c is not None and c.is_inside(u["x"], u["z"]) is True:
            return "on", "inside the city"
        near = [(e, _dist(u, e)) for e in foes if _dist(u, e) <= rng + PW_MARGIN_M]
        if not near:
            return None, ""
        ground = [(e, d) for e, d in near if not tac.foe_on_wall(e)]
        if ground:
            e, d = min(ground, key=lambda x: x[1])
            return "on", "enemy %s not on the wall at %.0f m" % (e["id"], d)
        return "off", "only enemies on the wall within %.0f m: %s" % (
            rng + PW_MARGIN_M, ", ".join(e["id"] for e, _d in sorted(near, key=lambda x: x[1])))

    def lines(self, tac, st, foes):
        now = st.get("tick", 0)
        if st.get("phase") == "deploy":
            return []
        if not tac.cap("fire"):
            if not self.told:
                self.told = True
                tac.log("Siege attack: PW1: the bridge reports no call fire, pila units are not steered")
            return []
        sa = getattr(tac, "siege_attack", None)
        phase = getattr(sa, "phase", None)
        ho = getattr(tac, "hands_off", None) or set()
        out = []
        seen = set()
        own = tac.own(st)
        alive = {u["id"] for u in own}
        for u in own:
            uid = u["id"]
            rng = pila_range(tac, u)
            if rng is None or uid in ho:
                continue
            seen.add(uid)
            want, why = self.wanted(tac, u, rng, foes, now, phase)
            s = self.state.setdefault(uid, {"want": "on", "t": None})
            if want is not None and want != s["want"]:
                s["want"], s["t"] = want, now
                out.append("o=%s,fire,%d" % (uid, 1 if want == "on" else 0))
                tac.log("Siege attack: PW1: %s fire at will %s (%s)" % (uid, want, why))
            elif s["want"] == "off" and s["t"] is not None and now - s["t"] >= PW_REPEAT_S:
                s["t"] = now
                out.append("o=%s,fire,0" % uid)
        # units held OFF that left the list (dead, ammo gone, handed to the game AI): forget them; a living unit that
        # is not handed off gets fire at will back
        for uid in [k for k, s in self.state.items() if k not in seen]:
            s = self.state.pop(uid)
            if s["want"] == "off" and uid not in ho and uid in alive:
                out.append("o=%s,fire,1" % uid)
                tac.log("Siege attack: PW1: %s fire at will on (no longer steered)" % uid)
        return out


def lines(tac, st, foes):
    """Hook entry: bridge lines o=<id>,fire,1|0 of this step (only changes and the safety repeat)."""
    pw = getattr(tac, "pilawall", None)
    if pw is None:
        pw = tac.pilawall = PilaWall()
    return pw.lines(tac, st, foes)
