"""twai_genabil.py - Z23: abilities of the general (com_* of the DeI table unit_special_abilities).

What is known (Z13x, Z23, data twai_abilities.json, twai_general_effects.json):
  - The general's unit type has NO com_* in its active_abilities. The abilities come from the commander's skills and
    traits through the effects rom_general_ability_enable_<name> (rally, inspire, inspire_group, rally_and_inspire,
    raise_banner, battle_rhythm, second_wind_group, war_cry). 190 traits give rally + inspire (faction leader traits,
    Roman rank traits from rank 3, ...); skills give the others from level 2.
  - The bridge sends them like every ability: o=<general>,ability,<key> = perform_special_ability(key). An unknown key is a
    caught Lua error (twai_log.txt "order o=...: ability failed: ..."), it does not stop the bridge (G13u: invalid special
    ability name). can_perform_special_ability stays forbidden (Z2b). The game cannot be asked whether an ability is ready,
    so TWAI counts uses and recharge itself and learns from the failure lines of twai_log.txt (report_failed).
  - Ranges are from the general's position (rally/inspire/raise banner 75 m, battle rhythm 45 m): the general stands 70 m
    behind the line, so only the units next to him are in reach. step_spot() lets him step up to a wavering unit when
    that is safe (no enemy within STEP_SAFE_M of the spot).

Reflexes (code = reflex, Claude = decision):
  rally: an own unit in reach is wavering (weak and in contact, or loses men fast) or routing men are in reach.
  inspire (group > unit > rally&inspire): two or more own units in reach are in melee or about to be.
  raise banner: three own units in melee in reach and they are not stronger than the enemy next to them.
  war cry: three enemies in reach and own units in melee with them.
  battle rhythm: first melee next to the general (reach 45 m).
  stand & fight: one try per unit that is in melee with less than 40 % of its men, only for the general (when the
  commander has it or his data is unknown) and units whose json active_abilities contain the key; one refusal switches
  it off for everybody (SN3c fix 16.11.: game error "unit '13' does not support this special ability").
Claude may order one by directive {"action": "ability", "ability": "rally"|"inspire"|"war_cry"|...} on the general.
GA3 (owner 07.12., switch GA3_ON): a refusal after an accepted use means "not ready or used up" (retry, 3 in a row =
off), only a refusal of a never accepted key may mean "not supported" (one retry after 60 s, then GA2); owner cooldowns
for rally and inspire; rally on the H1 morale of important units (line 1, on the wall) or of 2+ units, not on men lost;
inspire when 2+ units in melee need it; never rally and inspire on the same units within 60 s.
"""

from twai_unitq import read_json_or   # P2b T17 M6
import twai_tripwire as TRIP   # P2b tripwires (log only)
import json
import math
import os
import re
import time

import twai_strength as STR1M   # STR1 fix 09.12.: banner ratio from stats with the global switch
import twai_breakuse as BU   # GA3: H1 break score of own units (B2b's accessor; it does not import twai_tactics)

# ability name (as Claude says it) -> keys in preference order
NAMES = {
    "rally": ["com_rally", "com_rally_and_inspire"],
    "inspire": ["com_inspire_group", "com_inspire_unit", "com_rally_and_inspire"],
    "rally_and_inspire": ["com_rally_and_inspire"],
    "war_cry": ["com_war_cry_group", "com_war_cry"],
    "raise_banner": ["com_raise_banner"],
    "battle_rhythm": ["com_battle_rhythm"],
    "second_wind": ["com_second_wind_group", "com_second_wind"],
}
ABILITY_ENUM = sorted(NAMES)

# effect rom_general_ability_enable_<x> -> keys it opens
ENABLE = {
    "rally": ["com_rally"], "inspire": ["com_inspire_unit"], "inspire_group": ["com_inspire_group"],
    "rally_and_inspire": ["com_rally_and_inspire"], "raise_banner": ["com_raise_banner"],
    "battle_rhythm": ["com_battle_rhythm"], "second_wind_group": ["com_second_wind_group"],
    "war_cry": ["com_war_cry_group", "com_war_cry"],
}
ENABLE_PREFIX = "rom_general_ability_enable_"
# ATTFIX1: per game (twai_game.GENABIL_*; Rome II has no twai_game.py and keeps the values above and below). Attila: the
# enable effect is att_effect_general_ability_enable_<name>_<level>, the battle key att_gen_<family>_<level 01..05>.
# The module keeps one internal key per ability (com_rally, ...) and sends/reads the wire key (GenAbil.wire).
try:
    import twai_game as _GM
except ImportError:      # Rome II
    _GM = None
ENABLE_SCOPE = getattr(_GM, "GENABIL_SCOPE", "this_general")
LEVEL_SUFFIX = bool(getattr(_GM, "GENABIL_LEVEL_SUFFIX", False))
KEY_PREFIX = getattr(_GM, "GENABIL_KEY_PREFIX", None)       # wire key prefix; None: no wire keys (Rome II)
WIRE = dict(getattr(_GM, "GENABIL_WIRE", {}))               # effect name -> (internal key, wire key format)
if _GM is not None and hasattr(_GM, "GENABIL_ENABLE_PREFIX"):
    ENABLE_PREFIX = _GM.GENABIL_ENABLE_PREFIX
for _n, _ks in dict(getattr(_GM, "GENABIL_NAMES", {})).items():
    NAMES[_n] = list(_ks)
ABILITY_ENUM = sorted(NAMES)
WIRE_LEVELS = tuple(getattr(_GM, "GENABIL_LEVELS", ()))
# wire key -> internal key, every level
WIRE_REV = {fmt % n: ck for (ck, fmt) in WIRE.values() for n in WIRE_LEVELS}


WIRE_FMT = {ck: fmt for (ck, fmt) in WIRE.values()}     # internal key -> wire key format


def canon_key(key):
    """Internal key of a wire key (att_gen_rally_03 -> com_rally); any other key is returned as it is."""
    return WIRE_REV.get(key, key)


ASSUMED = ("com_rally", "com_inspire_unit")     # no campaign data: the two basic ones are tried

# (range m, recharge s, active s, uses; -1 = unlimited) - fallback when twai_abilities.json is missing
INFO = {
    "com_rally": (75, 180, 60, 3), "com_inspire_unit": (75, 240, 60, 3), "com_inspire_group": (75, 240, 60, 3),
    "com_rally_and_inspire": (75, 240, 60, 3), "com_raise_banner": (75, 240, 60, 2), "com_battle_rhythm": (45, 0, 60, 1),
    "com_second_wind_group": (75, 0, 90, 1), "com_second_wind": (75, 0, 60, 1), "com_war_cry": (0, 100, 20, -1),
    "com_war_cry_group": (75, 240, 30, -1),
}
STAND_KEY = "com_we_stand_and_fight"

REACH_MARGIN_M = 5.0        # reach = range - this
STEP_MAX_M = 140.0          # the general steps up to a wavering unit this far away at most
STEP_STANDOFF_M = 45.0      # ... and stops this far from it, on the side of his own back
STEP_SAFE_M = 70.0          # no enemy this close to the spot he steps to (and no free shock cavalry within 150 m)
STEP_MAX_S = 25.0           # one step-up lasts at most this long, then STEP_COOL_S pause
STEP_COOL_S = 40.0
GAP_S = 8.0                 # between two abilities of the general
BAD_RETRY_S = 90.0          # after a failure the key waits this long; the second failure switches it off
WAVER_SHARE = 0.60          # wavering: less than this share of the starting men and in contact (or losing men)
WAVER_LOSS = 6              # ... or this many men lost in 10 s in contact
ROUT_MEN = 40               # routing men in reach that justify a rally
INSPIRE_UNITS = 2           # units in melee in reach for inspire
INSPIRE_MEN = 150           # ... with at least this many men together
CRY_FOES = 3                # enemies in reach for the war cry
BANNER_UNITS = 3
BANNER_RATIO = 1.15         # raise banner when own men in melee are less than this times the enemy's next to them
STAND_SHARE = 0.40          # stand & fight: unit size below this share
STAND_BAD_MAX = 1           # stand & fight: refusals that switch it off for everybody (SN3c fix: was 2)
SURVIVE_S = 20.0            # crash guard: state file newer than the marker by this much = the bridge lived on
REQUEST_WAIT_S = 30.0       # an ordered ability that is not ready is dropped after this long
# GA2 (G-FX23 23.11.: com_war_cry_group and com_war_cry refused with "does not support this special ability", the key
# stayed in Claude's list and was tried again): the first such answer switches the key off for the rest of the battle
# and drops it from the briefing list (self.avail). Other refusals keep the old retry rule (BAD_RETRY_S, 2nd = off).
GA2_ON = True
GA2_TEXT = "does not support this special ability"
# GA3 (owner 07.12., game test 20261207_114542 battle D): the game answers "does not support this special ability"
# also when a key it accepted before is not ready or used up (com_rally accepted 12:53, refused 13:00 and dropped by
# GA2; com_inspire_unit the same). Owner values 07.12. (DeI): Rally about 60 s active, cooldown about 175 s from
# activation; Inspire about 60 s, about 230 s; about 3 uses each, more tries are welcome (the game refuses or not).
GA3_ON = True
GA3_CD = {"com_rally": 175.0, "com_inspire_unit": 230.0, "com_inspire_group": 230.0}   # owner 07.12.: s from activation
GA3_ACTIVE_S = 60.0         # owner 07.12.: rally and inspire last about 60 s (no new use of the family meanwhile)
GA3_REFUSE_MAX = 3          # refusals in a row after an accepted use that stop the key for the battle (brief GA3)
GA3_RETRY_FLOOR_S = 60.0    # after such a refusal the next try waits this long at least (and the cooldown from activation)
GA3_FIRST_RETRY_S = 60.0    # a never accepted key refused as "not supported" gets one retry after this long, then GA2
GA3_WAVER_AT = BU.RALLY_AT  # H1 break score (70, near break) of a unit that wavers (owner B2b 17.11. for the step-up)
GA3_IMPORTANT_AT = 55       # ... of an important unit (line 1, on the wall): its morale drops (mid of "shaken" 40-69)
GA3_INSPIRE_AT = 40         # ... of a unit in melee that needs the bonus ("shaken"); important units count, but one
#                             of the units must be shaken or clearly losing (owner 07.12.: sparingly)
# GA3 fix (owner game test 09.12.): inspire reaches much less than the data effect_range (75 m): about 35 m (owner
# value from the game test), and only the nearest N own units get it (pack unit_special_abilities: com_inspire_unit 3,
# com_inspire_group 5, the count byte after effect_range; com_rally and the combined ability are -1 = unlimited).
GA3_INSPIRE_RANGE_M = 35.0
GA3_INSPIRE_TARGETS = {"com_inspire_unit": 3, "com_inspire_group": 5}
GA3_INSPIRE_SAFE_M = 40.0   # owner 09.12.: for an inspire step the general rides to 30 m behind the needy unit (reach
                            # 35 - 5, both guessed by the owner); no enemy this close to that spot (STEP_SAFE_M 70 made
                            # the step impossible: the needy units are in melee; 25 m let him reach melee in
                            # test_twai_tactics' old-rule run, 40 m keeps him out: the enemy in front of the needy unit
                            # is about 30 m + its depth away). He casts and rides back (the step ends after the use).
GA3_INSPIRE_TARGETS_DEFAULT = 3     # TWAI guess for any other inspire key (owner: three nearest)
GA3_OVERLAP_S = 60.0        # owner 07.12.: never rally and inspire on the same units within this long
GA3_IMPORTANT_ROLES = ("line1",)   # line 1 (also the VIL1/VIL4e gap and street holders and the fort holders)
GA3_IMPORTANT_SIEGE = ("wall", "block", "street", "door")   # tac.siege_roles: wall, gate block, street and door holders
GA3_RALLY_KEYS = ("com_rally", "com_rally_and_inspire")
GA3_INSPIRE_KEYS = ("com_inspire_unit", "com_inspire_group", "com_rally_and_inspire")
# GA3s (owner 07.12.: "the general should ride briefly into reach of the units that need it, and then go back"): the
# step-up also for inspire (the GA3 inspire rule on the units just out of reach, a spot that covers most of them), in
# every battle kind with an own general place (field, VIL4e/VIL4h village square, FORT1 plaza, siege defence behind the
# fight), never on an SU1g job, a GEN3 strike or an escape. Off: step_spot as before (rally, field only).
GA3S_ON = True
GA3S_RING_IN_M = 10.0       # TWAI guess: in a village or fort the step spot stays this far inside the nearest holder slot


from twai_unitq import dist_pt as dist


from twai_unitq import xz_pos as pos
from twai_unitq import LogTailBase as _LogTailBase   # P2b B logtail


def _wire_add(wire, key, wk):
    """ATTFIX1: add wire key wk to wire[key], the list sorted high level first (the key names end in the level)."""
    if wire is not None and wk:
        lst = wire.setdefault(key, [])
        if wk not in lst:
            lst.append(wk)
            lst.sort(reverse=True)


def _enabled(effect):
    """ATTFIX1: (internal keys, wire key or None) an enable effect opens, or ([], None). Rome II: ENABLE_PREFIX + name;
    Attila: name_<level> (the level picks the wire key att_gen_<family>_<level>)."""
    name = effect[len(ENABLE_PREFIX):]
    wire = None
    if LEVEL_SUFFIX:
        base, _, lv = name.rpartition("_")
        if not (base and lv.isdigit()):
            return [], None
        name = base
        if name in WIRE and int(lv) in WIRE_LEVELS:
            return [WIRE[name][0]], WIRE[name][1] % int(lv)
    return ENABLE.get(name, []), wire


def commander_abilities(pb_lines, eff, wire=None):
    """Keys the AI commander has from skills and traits. pb_lines = lines of twai_prebattle.txt, eff = twai_general_effects.json.
    Returns (dict key -> source text, known). known False: no usable file (then the basic two are assumed by the caller).
    ATTFIX1: wire (a dict, Attila) is filled with internal key -> wire keys, the highest level first."""
    if not pb_lines:
        return {}, False
    skills_db, traits_db = (eff or {}).get("skills", {}), (eff or {}).get("traits", {})
    kv = {}
    for l in pb_lines:
        if "=" in l:
            k, v = l.split("=", 1)
            kv.setdefault(k, v.strip())
    player = kv.get("player_faction", "")
    side = None
    for sd in ("attacker", "defender"):
        fac = kv.get(sd + ".faction")
        if fac and fac not in ("nil", "-") and player not in ("", "nil", "-") and fac != player:
            side = sd
    if side is None:
        return {}, False
    out = {}
    for l in pb_lines:
        if l.startswith(side + ".trait="):
            k = l.split("=", 1)[1].split(" ")[0]
            lv = l.split("level=")[-1].split(" ")[0] if "level=" in l else "1"
            try:
                lvn = int(lv)
            except ValueError:
                lvn = 1
            t = traits_db.get("%s_%d" % (k, lvn)) or traits_db.get(k) or {}
            for e in t.get("effects", []):
                if e.get("effect", "").startswith(ENABLE_PREFIX) and e.get("scope", ENABLE_SCOPE).startswith(ENABLE_SCOPE):
                    keys, wk = _enabled(e["effect"])
                    for key in keys:
                        out.setdefault(key, "trait %s" % k)
                        _wire_add(wire, key, wk)
        elif l.startswith(side + ".skill="):
            k = l.split("=", 1)[1].strip()
            s = (skills_db.get(k) or {}).get("levels", {})
            # the game does not report the skill level: from level 2 on the ability is there, so it is only a candidate
            for lv in ("2", "3"):
                for e in s.get(lv, []):
                    if e.get("effect", "").startswith(ENABLE_PREFIX):
                        keys, wk = _enabled(e["effect"])
                        for key in keys:
                            out.setdefault(key, "skill %s (level unknown)" % k)
                            _wire_add(wire, key, wk)
    return out, True


class GenAbil:
    def __init__(self, log=None, abil_path=None):
        self.log = log or (lambda s: None)
        self.info = dict(INFO)
        self.names = {}
        if abil_path:
            try:
                with open(abil_path, "r", encoding="utf-8") as f:
                    for k, v in json.load(f).items():
                        if (k.startswith("com_") or (KEY_PREFIX and k.startswith(KEY_PREFIX))) and isinstance(v, dict):
                            self.info[k] = (v.get("effect_range", 0) or 0, max(0, v.get("recharge_time", 0) or 0),
                                            max(0, v.get("active_time", 0) or 0), v.get("num_uses", -1))
                            self.names[k] = (v.get("name") or k).split("\n")[0]
            except (OSError, ValueError):
                pass
        self.avail = {}        # key -> source
        self.wire = {}         # ATTFIX1 (Attila): internal key -> wire keys still to try, best first; {} in Rome II
        self.known = False     # campaign data read
        self.used = {}         # key -> number of sends
        self.last = {}         # key -> tick of the last send
        self.last_any = -99.0
        self.bad = {}          # key -> [failures, tick of the last failure]
        self.confirmed = set()
        self.requests = []     # [name, tick, reason]
        self.stand_sent = set()
        self.stand_bad = 0
        self.step = None       # (unit id, tick start)
        self.step_cool = -99.0
        self.step_p = None     # GA3s: the running inspire step spot
        self.sent_log = []     # (tick, unit, key, why) for reports and tests
        self.probe = set()     # keys the data does not give the commander: tried once, the game decides
        self.dir = None        # game folder (crash guard marker files); None in tests
        self.disabled = False
        self.ga3 = {}          # GA3: key -> dict(ok, streak, next, off, act, retried)
        self.ga3_cover = {}    # GA3: "rally"|"inspire" -> (tick, unit ids) of the last use
        self._ga3_ids = None   # GA3: unit ids the reflex chose the ability for (set by reflex, read by lines)
        self._ga3_held = set()  # GA3: (key, family, use tick) already logged as held back
        self.set_assumed()

    # ------------------------------------------------------------------ availability
    def set_assumed(self):
        self.avail = {k: "assumed (no campaign data)" for k in ASSUMED}
        self.known = False
        self.probe = set(ASSUMED)     # sent once until the bridge log shows that the game accepted the key
        self.wire = {k: self._levels(k) for k in ASSUMED if k in WIRE_FMT}   # ATTFIX1: Attila: every level is tried in turn
        self._apply_wire()

    @staticmethod
    def _levels(key):
        """ATTFIX1: the wire keys of an internal key, highest level first (no data: the game decides which one it has)."""
        return [WIRE_FMT[key] % n for n in sorted(WIRE_LEVELS, reverse=True)]

    def to_wire(self, lines):
        """ATTFIX1 (Attila): the order lines o=<id>,ability,<internal key> of this step with the wire key (att_gen_rally_03)
        for every internal key that has one; other lines and Rome II (no wire keys) come back as they are."""
        if not self.wire:
            return lines
        out = []
        for l in lines:
            head, sep, key = l.rpartition(",ability,")
            out.append(head + sep + self.wire_key(key) if sep and key in self.wire else l)
        return out

    def wire_key(self, key):
        """ATTFIX1: the key the bridge gets: the best wire key still in the list, else the internal key (Rome II)."""
        w = self.wire.get(key)
        return w[0] if w else key

    def _apply_wire(self):
        """ATTFIX1: the data of the game's wire key (range, recharge, active, uses, name) stands for the internal key."""
        for k, w in self.wire.items():
            if w and w[0] in self.info:
                self.info[k] = self.info[w[0]]
                self.names[k] = self.names.get(w[0], k)

    # ------------------------------------------------------------------ crash guard (as twai_<kind>_trying.txt of Z13y)
    def marker(self, kind):
        return os.path.join(self.dir, "twai_genabil_%s.txt" % kind) if self.dir else None

    def guard_check(self):
        """At the start: off by hand (twai_genabil_off.txt), off after a crash (twai_genabil_bad.txt), or the last session
        ended with a general ability order that never got an answer (twai_genabil_trying.txt): then the bridge probably
        died on it, so the abilities stay off and twai_genabil_bad.txt is written."""
        if not self.dir:
            return
        off, bad, trying = self.marker("off"), self.marker("bad"), self.marker("trying")
        why = None
        if os.path.exists(off):
            why = "twai_genabil_off.txt exists"
        elif os.path.exists(bad):
            why = "twai_genabil_bad.txt exists (delete it to try again)"
        elif os.path.exists(trying):
            alive = False       # the bridge kept writing the state for 20 s or more after the order: it did not die on it
            try:
                alive = os.path.getmtime(os.path.join(self.dir, "twai_state.txt")) - os.path.getmtime(trying) >= SURVIVE_S
            except OSError:
                pass
            if alive:
                try:
                    os.remove(trying)
                except OSError:
                    pass
                self.log("General abilities: the last session ended after an unanswered order, but the bridge lived on: ignored")
            else:
                why = "the last session ended on an unanswered ability order (twai_genabil_trying.txt)"
                try:
                    with open(bad, "w", encoding="utf-8") as f:
                        f.write("crash guard: %s\n" % open(trying, "r", encoding="utf-8", errors="replace").read().strip())
                    os.remove(trying)
                except OSError:
                    pass
        if why:
            self.disabled = True
            self.avail = {}
            self.log("General abilities OFF: %s" % why)

    def _mark_try(self, key, unit, now):
        p = self.marker("trying")
        if p and key not in self.confirmed and not os.path.exists(p):
            try:
                with open(p, "w", encoding="utf-8") as f:
                    f.write("%s %s tick %d\n" % (unit, key, now))
            except OSError:
                pass

    def _clear_try(self):
        p = self.marker("trying")
        if p and os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass

    def set_commander(self, pb_lines, eff):
        if self.disabled:
            return
        wire = {}
        keys, known = commander_abilities(pb_lines, eff, wire)
        if not known:
            self.set_assumed()
            self.log("General abilities: no usable campaign data, trying %s" % ", ".join(sorted(self.avail)))
            return
        self.known = True
        self.avail = dict(keys)
        self.wire = wire
        self.probe = set()
        for k in ASSUMED:          # the data may be incomplete: the basic two are tried once even when it says no
            if k not in self.avail and not any(x in self.avail for x in NAMES["rally" if k == "com_rally" else "inspire"]):
                self.avail[k] = "probe (the data says no, the game decides)"
                self.probe.add(k)
                if k in WIRE_FMT:
                    self.wire[k] = self._levels(k)
        self._apply_wire()
        self.log("General abilities: %s" % ("; ".join("%s (%s)" % (k, s) for k, s in sorted(self.avail.items()))
                                            or "none"))

    def reach(self, key):
        return max(0.0, (self.info.get(key, (75,))[0] or 75) - REACH_MARGIN_M)

    def inspire_reach(self, key):
        """GA3 fix: the real inspire reach: the smaller of the data range and GA3_INSPIRE_RANGE_M, minus the margin."""
        return max(0.0, min(self.info.get(key, (75,))[0] or 75, GA3_INSPIRE_RANGE_M) - REACH_MARGIN_M)

    def inspire_cover(self, st, tac, g, p, key, cands):
        """GA3 fix: the units of `cands` that an inspire from spot `p` really reaches: within inspire_reach and among the
        nearest N own units (all own units count for the ranking, needy or not)."""
        n = GA3_INSPIRE_TARGETS.get(key, GA3_INSPIRE_TARGETS_DEFAULT)
        R = self.inspire_reach(key)
        allu = sorted((u for u in tac.own(st) if u["id"] != g["id"] and not TRIP.rt(u, "T01-202", "twai_genabil.GenAbil.inspire_cover") and u["men"] > 0),
                      key=lambda u: dist(pos(u), p))
        got = {u["id"] for u in allu[:n] if dist(pos(u), p) <= R}
        return [u for u in cands if u["id"] in got]

    def ready(self, key, now):
        if key not in self.avail:
            return False
        b = self.bad.get(key)
        if b and (b[0] >= 2 or now - b[1] < BAD_RETRY_S):
            return False
        rng, rech, act, uses = self.info.get(key, (75, 240, 60, 3))
        n = self.used.get(key, 0)
        if GA3_ON and key in self.ga3 and (self.ga3[key]["off"] or now < self.ga3[key]["next"]):
            return False        # GA3: stopped after 3 refusals, or waiting for its retry
        if key in self.probe and key not in self.confirmed and n >= 1:
            return False        # a probe is sent once; the game's answer decides (report)
        if GA3_ON and key in GA3_CD:
            rech = GA3_CD[key]  # GA3: owner cooldown; no use limit, the game's refusals stop it
        elif uses is not None and uses >= 0 and n >= uses:
            return False
        t = self.last.get(key)
        if t is not None and now - t < max(rech, act, 1):
            return False
        return True

    def pick(self, name_or_keys, now):
        keys = NAMES.get(name_or_keys, [name_or_keys]) if isinstance(name_or_keys, str) else name_or_keys
        for k in keys:
            if self.ready(k, now):
                return k
        return None

    def status_text(self, now):
        """One line for Claude's briefing: which abilities the general has and which are ready."""
        if not self.avail:
            return "General abilities: none."
        parts = []
        for k in sorted(self.avail):
            rng, rech, act, uses = self.info.get(k, (75, 240, 60, 3))
            left = "" if uses is None or uses < 0 else ", %d of %d left" % (max(0, uses - self.used.get(k, 0)), uses)
            if GA3_ON and k in GA3_CD:
                left = ", used %d" % self.used.get(k, 0)    # GA3: no fixed limit, the game decides
            state = "ready" if self.ready(k, now) else ("used" if self.used.get(k) else "off")
            parts.append("%s %s (reach %d m%s)" % (self.names.get(k, k), state, rng, left))
        return "General abilities (code uses them as reflexes, you may order one with an ability directive): " + "; ".join(parts) + "."

    # ------------------------------------------------------------------ Claude's order
    def request(self, name, now):
        """Directive from Claude. Returns a warning text or None."""
        if name not in NAMES:
            return "Directive discarded (unknown ability %r, use one of %s)" % (name, ", ".join(ABILITY_ENUM))
        if not any(k in self.avail for k in NAMES[name]):
            return "Ability %s refused: the general does not have it (has: %s)" % (name, ", ".join(sorted(self.avail)) or "none")
        if self.pick(name, now) is None:
            return "Ability %s refused: not ready (used up or recharging)" % name
        self.requests = [r for r in self.requests if r[0] != name]
        self.requests.append([name, now, "Claude"])
        return None

    def report(self, unit, key, ok, text=""):
        """Result line of the bridge for an ability order (parsed from twai_log.txt by the commander)."""
        wk, key = key, canon_key(key)   # ATTFIX1: the bridge names the wire key (att_gen_rally_03), the module the internal key
        if not key.startswith("com_"):
            return
        self._clear_try()
        if not ok and self._wire_next(key, wk, text or ""):
            return
        if GA3_ON and key != STAND_KEY and self.ga3_report(unit, key, ok, text or ""):
            return
        if ok:
            if key not in self.confirmed:
                self.confirmed.add(key)
                self.log("General ability %s: the game accepted %s on %s" % (self.names.get(key, key), key, unit))
            return
        if key == STAND_KEY:
            self.stand_bad += 1
            self.log("General ability: %s failed on %s (%s)" % (key, unit, text[:80]))
            return
        b = self.bad.setdefault(key, [0, 0.0])
        b[0] += 1
        b[1] = self.last.get(key, 0.0)
        if self.used.get(key):
            self.used[key] -= 1          # a refused order was not a use
        if GA2_ON and GA2_TEXT in (text or ""):
            self.drop_unsupported(key, b)   # GA2: the general does not have it: off at once, out of Claude's list
            return
        self.log("General ability: %s refused by the game (%s) - %s" % (
            key, text[:100], "off for good" if b[0] >= 2 else "retry in %d s" % BAD_RETRY_S))

    def _wire_next(self, key, wk, text):
        """ATTFIX1 (Attila): the game says the general does not support wire key wk (a never accepted key): try the next
        lower level of the same ability at once, or ignore a late answer of a key already given up. True when handled.
        The last wire key left goes the normal way (GA3 retry, then GA2 drop)."""
        lst = self.wire.get(key)
        if wk == key or not lst or not (GA2_ON and GA2_TEXT in text) or key in self.confirmed:
            return False
        if self.ga3.get(key, {}).get("ok", 0) > 0:
            return False
        if wk not in lst:
            return True          # a late answer for a level that was given up
        if wk != lst[0] or len(lst) < 2:
            return False
        lst.pop(0)
        for d in (self.used, self.last, self.ga3, self.bad):
            d.pop(key, None)
        self._apply_wire()
        self.log("ATTFIX1: %s not supported by this general, trying %s next" % (wk, lst[0]))
        return True

    def ga3_report(self, unit, key, ok, text):
        """GA3: True when handled. An accepted use counts and clears the refusal streak. A refusal of a key the game
        accepted before is "not ready or used up": retry after GA3_RETRY_FLOOR_S and the cooldown from the last
        activation, GA3_REFUSE_MAX in a row stop it. A never accepted key refused as "not supported" gets one retry after
        GA3_FIRST_RETRY_S; other first refusals keep the old rule (False)."""
        g = self.ga3.setdefault(key, {"ok": 0, "streak": 0, "next": -1e9, "off": False, "act": None, "retried": False})
        if ok:
            g["ok"] += 1
            g["streak"] = 0
            g["act"] = self.last.get(key)
            self.confirmed.add(key)
            self.log("GA3: %s accepted on %s (use %d)" % (key, unit, g["ok"]))
            return True
        sent = self.last.get(key, 0.0)
        if g["ok"] > 0 or key in self.confirmed:
            if self.used.get(key):
                self.used[key] -= 1          # a refused order was not a use
            if g["act"] is None:
                self.last.pop(key, None)
            else:
                self.last[key] = g["act"]    # the cooldown counts from the last activation
            g["streak"] += 1
            if g["streak"] >= GA3_REFUSE_MAX:
                g["off"] = True
                self.log("GA3: %s refused %d times in a row after %d accepted uses: off for the rest of the battle"
                         % (key, g["streak"], g["ok"]))
            else:
                cd = GA3_CD.get(key, self.info.get(key, (75, 240, 60, 3))[1])
                g["next"] = max(sent + GA3_RETRY_FLOOR_S, (g["act"] if g["act"] is not None else -1e9) + cd)
                self.log("GA3: %s refused after %d accepted uses (not ready or used up, not 'not supported'): "
                         "refusal %d of %d, retry at tick %.0f" % (key, g["ok"], g["streak"], GA3_REFUSE_MAX, g["next"]))
            return True
        if GA2_ON and GA2_TEXT in text and not g["retried"]:
            if self.used.get(key):
                self.used[key] -= 1
            self.last.pop(key, None)
            g["retried"] = True
            g["next"] = sent + GA3_FIRST_RETRY_S
            self.log("GA3: %s refused on the first try (\"not supported\"): one retry in %d s" % (key, GA3_FIRST_RETRY_S))
            return True
        return False

    def drop_unsupported(self, key, b):
        """GA2: the game says the general does not support `key`: off for the rest of the battle (bad count 2, as two
        failures) and out of self.avail (status_text, ability_names, request). Claude's waiting orders for an ability
        name without any key left are dropped."""
        b[0] = max(b[0], 2)
        self.avail.pop(key, None)
        self.probe.discard(key)
        left = [r for r in self.requests if any(k in self.avail for k in NAMES.get(r[0], [r[0]]))]
        gone = [r[0] for r in self.requests if r not in left]
        self.requests = left
        self.log("GA2: %s refused by the game (the general does not support it): off for the rest of the battle, "
                 "dropped from Claude's ability list%s" % (key, (" (order %s dropped)" % ", ".join(gone)) if gone else ""))

    # ------------------------------------------------------------------ reflexes
    def wavering(self, tac, u, foes, now):
        init = tac.init_men.get(u["id"], u["men"]) or 1
        in_c = bool(tac.contacts(u, foes))
        lost = tac.losses(u["id"], now)
        return (u["men"] < WAVER_SHARE * init and (in_c or lost >= 3)) or (in_c and lost >= WAVER_LOSS)

    def lines(self, st, tac, foes):
        """Bridge lines o=<id>,ability,<key> for this step."""
        now = st["tick"]
        out = []
        gens = [u for u in tac.own(st) if tac.is_general(u) and u.get("kind") != "ship"]
        out += self.stand_lines(st, tac, foes)
        if not gens or not self.avail:
            self.requests = [r for r in self.requests if now - r[1] < REQUEST_WAIT_S] if gens else []
            return out
        g = gens[0]
        gp = pos(g)
        if now - self.last_any < GAP_S:
            return out
        key, why = None, None
        # 1. Claude's order
        req = None
        for r in list(self.requests):
            k = self.pick(r[0], now)
            if k:
                key, why, req = k, "ordered by Claude", r
                break
            if now - r[1] > REQUEST_WAIT_S:
                self.requests.remove(r)
                self.log("General ability %s ordered by Claude dropped: not ready" % r[0])
        # 2. reflexes
        if key is None:
            key, why = self.reflex(st, tac, foes, g, gp, now)
        if key and GA3_ON and self.ga3_blocked(key, st, tac, gp, now):
            key, why = None, None        # GA3: the other ability works on these units already (an order waits)
        if key and req is not None and req in self.requests:
            self.requests.remove(req)
        if key:
            if GA3_ON:
                self.ga3_cover_set(key, st, tac, gp, now)
            self._mark_try(key, g["id"], now)
            out.append("o=%s,ability,%s" % (g["id"], key))   # ATTFIX1: internal key; twai_general2 sends to_wire(...)
            self.used[key] = self.used.get(key, 0) + 1
            self.last[key] = now
            self.last_any = now
            self.sent_log.append((now, g["id"], key, why))
            self.log("General ability: %s %s - %s" % (g["id"], self.names.get(key, key), why))
        self._ga3_ids = None
        return out

    # ------------------------------------------------------------------ GA3 helpers
    def ga3_ids(self, st, tac, gp, key):
        """Unit ids an ability use works on: the ids the reflex chose, else every own unit in reach."""
        if self._ga3_ids is not None:
            return set(self._ga3_ids)
        R = self.reach(key)
        return {u["id"] for u in tac.own(st) if not tac.is_general(u) and dist(pos(u), gp) <= R}

    def ga3_blocked(self, key, st, tac, gp, now):
        """GA3: no rally while an inspire works on the same units (and back) within GA3_OVERLAP_S, no new use of a
        family while its last use is active (GA3_ACTIVE_S)."""
        ids = self.ga3_ids(st, tac, gp, key)
        for fam, keys in (("rally", GA3_RALLY_KEYS), ("inspire", GA3_INSPIRE_KEYS)):
            c = self.ga3_cover.get(fam)
            if not c:
                continue
            same = key in keys
            if (same and now - c[0] < GA3_ACTIVE_S) or (not same and now - c[0] < GA3_OVERLAP_S and ids & c[1]):
                if (key, fam, c[0]) not in self._ga3_held:      # once per use that holds it back
                    self._ga3_held.add((key, fam, c[0]))
                    self.log("GA3: %s held back: %s %.0f s ago on %s" % (
                        key, fam, now - c[0], ",".join(sorted(ids & c[1])) or "its units"))
                return True
        return False

    def ga3_cover_set(self, key, st, tac, gp, now):
        ids = self.ga3_ids(st, tac, gp, key)
        for fam, keys in (("rally", GA3_RALLY_KEYS), ("inspire", GA3_INSPIRE_KEYS)):
            if key in keys:
                self.ga3_cover[fam] = (now, ids)

    def ga3_important(self, tac, u):
        """Line 1 (gap, street and fort holders are line 1), a siege wall, block, street or door holder, or a unit on
        the wall."""
        if getattr(tac, "roles", {}).get(u["id"]) in GA3_IMPORTANT_ROLES:
            return True
        if (getattr(tac, "siege_roles", None) or {}).get(u["id"], ("",))[0] in GA3_IMPORTANT_SIEGE:
            return True
        try:
            return tac.elevated(u) is True
        except Exception:  # noqa
            return False

    def ga3_losing(self, tac, u, foes, now):
        """H4's "clearly losing" signal (twai_relief2.losing) against the enemies in contact; False on any error."""
        try:
            import twai_relief2 as R2   # late import: twai_relief2 imports this module
            near = [e for e in foes if dist(pos(e), pos(u)) < 45.0]
            return bool(near) and bool(R2.losing(tac, u, near, now)[0])
        except Exception:  # noqa
            return False

    def ga3_low(self, tac, u, foes, now, at):
        """Morale low: H1 break score at `at` or more (B2b accessor); the old waver rule without tac.h1."""
        if getattr(tac, "h1", None) is None:
            return self.wavering(tac, u, foes, now)
        s = BU.score(tac, u)
        return s is not None and s >= at

    def reflex(self, st, tac, foes, g, gp, now):
        own = [u for u in tac.own(st) if u["id"] != g["id"]]
        R = self.reach("com_rally")
        near = [u for u in own if dist(pos(u), gp) <= R]
        fighting = [u for u in near if any(dist(pos(e), pos(u)) < 45.0 for e in foes)]
        wav = [u for u in near if self.wavering(tac, u, foes, now)]
        routers = [u for u in st["units"] if u["side"] == "A" and u.get("kind") != "ship" and u.get("routing")
                   and u["men"] > 0 and dist(pos(u), gp) <= R]
        rout_men = sum(u["men"] for u in routers)
        need_rally = bool(wav) or rout_men >= ROUT_MEN
        fight_men = sum(u["men"] for u in fighting)
        need_inspire = len(fighting) >= INSPIRE_UNITS and fight_men >= INSPIRE_MEN
        if GA3_ON:   # GA3: morale (H1 break score), not men lost; important units first; 2+ units
            imp = [u for u in near if self.ga3_important(tac, u)]
            wav = ([u for u in imp if self.ga3_low(tac, u, foes, now, GA3_IMPORTANT_AT)]
                   + [u for u in near if u not in imp and self.ga3_low(tac, u, foes, now, GA3_WAVER_AT)])
            need_rally = bool([u for u in wav if u in imp]) or len(wav) >= 2 or rout_men >= ROUT_MEN
            needy = [u for u in fighting if u in imp or self.ga3_low(tac, u, foes, now, GA3_INSPIRE_AT)]
            need_inspire = (len(needy) >= INSPIRE_UNITS and sum(u["men"] for u in needy) >= INSPIRE_MEN
                            and any(self.ga3_low(tac, u, foes, now, GA3_INSPIRE_AT) or self.ga3_losing(tac, u, foes, now)
                                    for u in needy))   # owner 07.12.: sparingly, one of them shaken or losing
            ik = self.pick("inspire", now) or "com_inspire_unit"
            needy = self.inspire_cover(st, tac, g, gp, ik, needy)   # GA3 fix: only the units inspire really reaches
            need_inspire = (len(needy) >= INSPIRE_UNITS and sum(u["men"] for u in needy) >= INSPIRE_MEN
                            and any(self.ga3_low(tac, u, foes, now, GA3_INSPIRE_AT) or self.ga3_losing(tac, u, foes, now)
                                    for u in needy))
            self._ga3_ids = None
        foes_near = [e for e in foes if dist(pos(e), gp) <= self.reach("com_war_cry_group")]
        need_cry = len(foes_near) >= CRY_FOES and len(fighting) >= 2
        foe_men = sum(e["men"] for e in foes_near)
        need_banner = len(fighting) >= BANNER_UNITS and sum(STR1M.ratio_power(tac, u) for u in fighting) < BANNER_RATIO * max(sum(STR1M.ratio_power(tac, e) for e in foes_near), 1)
        r45 = self.reach("com_battle_rhythm")
        need_rhythm = sum(1 for u in fighting if dist(pos(u), gp) <= r45) >= 2
        if need_rally and need_inspire:
            k = self.pick(["com_rally_and_inspire"], now)
            if k:
                self._ga3_ids = [u["id"] for u in wav] + [u["id"] for u in fighting] if GA3_ON else None
                return k, "rally and inspire: %s wavering, %d units in melee" % (
                    ",".join(u["id"] for u in wav[:3]) or "routing men %d" % rout_men, len(fighting))
        if need_rally:
            k = self.pick("rally", now)
            if k:
                self._ga3_ids = ([u["id"] for u in wav] or [u["id"] for u in routers]) if GA3_ON else None
                what = ",".join("%s %d/%d" % (u["id"], u["men"], tac.init_men.get(u["id"], u["men"])) for u in wav[:3])
                if GA3_ON and getattr(tac, "h1", None) is not None:
                    what = ",".join("%s break %s" % (u["id"], BU.score(tac, u)) for u in wav[:3])
                return k, "rally: %s" % (what if what else "%d routing men in reach" % rout_men)
        if need_banner:
            k = self.pick("raise_banner", now)
            if k:
                return k, "raise banner: %d units in melee, %d men against %d" % (len(fighting), fight_men, foe_men)
        if need_inspire:
            k = self.pick("inspire", now)
            if k:
                if GA3_ON:
                    self._ga3_ids = [u["id"] for u in needy]
                    return k, "inspire: %d units in melee need it (%s)" % (len(needy), ",".join(u["id"] for u in needy[:4]))
                return k, "inspire: %d units in melee (%d men)" % (len(fighting), fight_men)
        if need_cry:
            k = self.pick("war_cry", now)
            if k:
                return k, "war cry: %d enemies in reach, %d own units in melee" % (len(foes_near), len(fighting))
        if need_rhythm:
            k = self.pick("battle_rhythm", now)
            if k:
                return k, "battle rhythm: first melee next to the general"
        return None, None

    def stand_lines(self, st, tac, foes):
        """Stand & fight: one try per unit in melee below STAND_SHARE of its men."""
        if self.stand_bad >= STAND_BAD_MAX or self.disabled:
            return []
        out = []
        for u in tac.own(st):
            uid = u["id"]
            if uid in self.stand_sent or not self.stand_has(tac, u):
                continue
            init = tac.init_men.get(uid, u["men"]) or 1
            if u["men"] < STAND_SHARE * init and tac.contacts(u, foes):
                self.stand_sent.add(uid)
                self._mark_try(STAND_KEY, uid, st["tick"])
                out.append("o=%s,ability,%s" % (uid, STAND_KEY))
                self.sent_log.append((st["tick"], uid, STAND_KEY, "%d of %d men in melee" % (u["men"], init)))
                self.log("General ability: %s stand & fight (%d of %d men in melee)" % (uid, u["men"], init))
        return out

    def stand_has(self, tac, u):
        """SN3c fix: the general (the commander has the key or his data is unknown: one probe) or a unit whose json
        active_abilities contain the key. Other units refuse it in the game."""
        if tac.is_general(u):
            return STAND_KEY in self.avail or not self.known
        try:
            return STAND_KEY in (tac.db.get(u.get("type")).get("active_abilities") or [])
        except Exception:
            return False

    # ------------------------------------------------------------------ stepping up
    def step_spot(self, g, spot, st, tac, foes, keep=None):
        """Where the general stands instead of `spot` when a wavering unit is just out of reach and it is safe, else None.
        GA3s: also for inspire; `keep` (ring_keep) clamps the spot into a village or fort square or the city, or None."""
        if not GA3S_ON:
            return self.rally_step(g, st, tac, foes)
        now = st["tick"]
        if step_busy(tac):
            self.step = None
            return None
        if self.step and now - self.step[1] > STEP_MAX_S:
            self.step, self.step_cool = None, now
            return None
        if now - self.step_cool < STEP_COOL_S:
            return None
        p = self.rally_step(g, st, tac, foes, keep, clear=False)
        if p is None and (self.step is None or self.step[0] == "inspire"):
            p = self.inspire_step(g, st, tac, foes, keep)
        if p is None:
            self.step = None
        return p

    def inspire_step(self, g, st, tac, foes, keep=None):
        """GA3s: the spot that brings most units needing inspire (GA3 rule, at least one just out of reach) into reach."""
        now = st["tick"]
        k = self.pick("inspire", now)
        c = self.ga3_cover.get("inspire")
        if k is None or (GA3_ON and c and now - c[0] < GA3_ACTIVE_S):
            return None
        gp, R = pos(g), self.inspire_reach(k)
        needy = [u for u in tac.own(st) if u["id"] != g["id"] and not TRIP.rt(u, "T01-204", "twai_genabil.GenAbil.inspire_step")
                 and dist(pos(u), gp) <= STEP_MAX_M and any(dist(pos(e), pos(u)) < 45.0 for e in foes)
                 and (self.ga3_important(tac, u) or self.ga3_low(tac, u, foes, now, GA3_INSPIRE_AT))]

        def cover(p):
            cov = self.inspire_cover(st, tac, g, p, k, needy)
            ok = (len(cov) >= INSPIRE_UNITS and sum(u["men"] for u in cov) >= INSPIRE_MEN
                  and any(self.ga3_low(tac, u, foes, now, GA3_INSPIRE_AT) or self.ga3_losing(tac, u, foes, now)
                          for u in cov))
            return cov if ok else None

        if cover(gp):   # in reach of enough: the reflex inspires from here (he holds a running step spot till then)
            return self.step_p if self.step and self.step[0] == "inspire" else None
        if not any(dist(pos(u), gp) > R for u in needy):
            return None
        refs = [pos(u) for u in needy] + ([(sum(u["x"] for u in needy) / len(needy),
                                            sum(u["z"] for u in needy) / len(needy))] if needy else [])
        best = None
        for r in refs:
            d = dist(r, gp) or 1.0
            q = min(1.0, min(STEP_STANDOFF_M, max(5.0, R - 5.0)) / d)
            p = tac.clamp_to_map((r[0] + (gp[0] - r[0]) * q, r[1] + (gp[1] - r[1]) * q))
            p = keep(p) if keep else p
            if p is None or not self.step_safe(p, st, tac, foes, GA3_INSPIRE_SAFE_M):   # GA3 fix 09.12. (2): 40 m
                continue
            cov = cover(p)
            if cov and (best is None or (len(cov), -dist(p, gp)) > (len(best[1]), -dist(best[0], gp))):
                best = (p, cov)
        if best is None:
            return None
        if self.step is None:
            self.step = ("inspire", now)
            self.log("GA3s: general %s steps up to inspire %s (%d units, spot %.0f/%.0f)" % (
                g["id"], ",".join(u["id"] for u in best[1][:4]), len(best[1]), best[0][0], best[0][1]))
        self.step_p = best[0]
        return best[0]

    def step_safe(self, p, st, tac, foes, safe_m=None):
        """No enemy within safe_m (default STEP_SAFE_M) of the spot and no free enemy shock rider within 150 m."""
        if any(dist(pos(e), p) < (STEP_SAFE_M if safe_m is None else safe_m) for e in foes):
            return False
        return not any(tac.is_free_cav(e, tac.own(st), True) and dist(pos(e), p) < 150.0 for e in foes)

    def rally_step(self, g, st, tac, foes, keep=None, clear=True):
        """Z23/B2b/GA3: the step-up to a wavering unit just out of rally reach (GA3s off: the whole old step_spot)."""
        now = st["tick"]
        if "com_rally" not in self.avail and "com_rally_and_inspire" not in self.avail:
            return None
        if self.pick("rally", now) is None or (clear and now - self.step_cool < STEP_COOL_S):
            return None
        if clear and self.step and now - self.step[1] > STEP_MAX_S:
            self.step, self.step_cool = None, now
            return None
        gp = pos(g)
        R = self.reach("com_rally")
        b2b = getattr(tac, "b2b", None)   # B2b (twai_breakuse): own break score 70+ instead of the waver rule
        cand = [u for u in tac.own(st) if u["id"] != g["id"] and R < dist(pos(u), gp) <= STEP_MAX_M
                and (b2b.rally_ok(tac, u, self.wavering(tac, u, foes, now)) if b2b else self.wavering(tac, u, foes, now))]
        if GA3_ON and cand and len(cand) < 2:   # GA3: step up only for an important unit or 2+ low units
            cand = [u for u in cand if self.ga3_important(tac, u)]
        if not cand:
            if clear:   # GA3s: step_spot ends a running step itself (an inspire step keeps its start tick)
                self.step = None
            return None
        n = min(cand, key=lambda u: dist(pos(u), gp))
        d = dist(pos(n), gp) or 1.0
        k = STEP_STANDOFF_M / d
        p = (n["x"] + (gp[0] - n["x"]) * k, n["z"] + (gp[1] - n["z"]) * k)
        if any(dist(pos(e), p) < STEP_SAFE_M for e in foes):
            return None
        if any(tac.is_free_cav(e, tac.own(st), True) and dist(pos(e), p) < 150.0 for e in foes):
            return None
        p = tac.clamp_to_map(p)
        if keep is not None:   # GA3s: inside the village or fort square or the city, still in reach of the unit
            p = keep(p)
            if p is None or dist(p, pos(n)) > R or not self.step_safe(p, st, tac, foes):
                return None
        if self.step is None or self.step[0] != n["id"]:
            self.step = (n["id"], now)
            self.log("General steps up to %s to rally it (%.0f m from him, spot %.0f/%.0f)" % (n["id"], d, p[0], p[1]))
        return p


# ---------------------------------------------------------------------- GA3s helpers
def step_busy(tac):
    """GA3s: why the general may not step up now (SU1g cover job, GEN3 or general strike, escape leg), or None."""
    d = getattr(tac, "__dict__", {})
    su = d.get("su1")
    j = getattr(su, "gen", None) if su is not None else None
    if j and j.get("su1g"):
        return "SU1g"
    g3 = d.get("gen3")
    if (g3 and g3.get("job")) or d.get("gen_strike"):
        return "strike"
    return "escape" if d.get("gen_esc") else None


def ring_keep(centre, slots=(), margin=GA3S_RING_IN_M, inside=None):
    """GA3s: a keep function for step_spot: the spot is pulled to at most (nearest slot - margin) from `centre` (village
    or fort square), then must lie inside (`inside(x, z)`, fort or city); returns the point or None."""
    c = (float(centre[0]), float(centre[1]))
    r = min(dist(s, c) for s in slots) - margin if slots else None

    def keep(p):
        if r is not None:
            if r <= 0.0:
                return None
            d = dist(p, c)
            if d > r:
                p = (c[0] + (p[0] - c[0]) * r / d, c[1] + (p[1] - c[1]) * r / d)
        if inside is not None and not inside(p[0], p[1]):
            return None
        return p
    return keep


def step_at(tac, st, g, foes, keep=None):
    """GA3s hook for the village, fort and siege general: the step-up spot or None (switch off, no GenAbil, error)."""
    ga = getattr(tac, "gabil", None)
    if not GA3S_ON or ga is None or g is None:
        return None
    try:
        return ga.step_spot(g, None, st, tac, foes, keep)
    except Exception as ex:  # noqa: BLE001
        if not getattr(ga, "_ga3s_err", False):
            ga._ga3s_err = True
            ga.log("GA3s: step-up error %s" % ex)
        return None


# ---------------------------------------------------------------------- files (commander)
def read_prebattle(game_dir, effects_path=None, max_age=1800):
    """(lines of a fresh twai_prebattle.txt or None, effects dict)."""
    eff = {}
    if effects_path:
        eff = read_json_or(effects_path, {})   # P2b T17 M6
    p = os.path.join(game_dir, "twai_prebattle.txt")
    try:
        if max_age is not None and time.time() - os.path.getmtime(p) > max_age:
            return None, eff
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read().splitlines(), eff
    except OSError:
        return None, eff


# Z13z5: the bridge logs "order A1.1,ability,com_rally: ability failed: ..." (without "o="; G13w4: no refusal was ever
# seen with the old pattern); every key is read, report() keeps com_* and the tactician the others
FAIL_RE = re.compile(r"order (?:o=)?([A-Z]\d+\.\d+),ability,([\w]+): (.*)$")
OK_RE = re.compile(r"\] ability ([A-Z]\d+\.\d+) (com_\w+|hard_\w+|att_gen_\w+)\s*$")   # LND1 fix 13.12.: hard_* = a ship's Row Hard (twai_landing.row_seen)


def parse_log_line(line):
    """(unit, key, ok, text) for a bridge log line about an ability order (refused: every key; accepted: com_* and hard_*), else None."""
    m = FAIL_RE.search(line)
    if m:
        return m.group(1), m.group(2), False, m.group(3)
    m = OK_RE.search(line)
    if m:
        return m.group(1), m.group(2), True, ""
    return None


class LogTail(_LogTailBase):
    """Reads new lines of twai_log.txt (the bridge writes the result of every refused order there)."""

    def parse(self, line):
        return parse_log_line(line)
