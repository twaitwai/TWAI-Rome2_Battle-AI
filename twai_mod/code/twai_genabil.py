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
"""

import json
import math
import os
import re
import time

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


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pos(u):
    return (u["x"], u["z"])


def commander_abilities(pb_lines, eff):
    """Keys the AI commander has from skills and traits. pb_lines = lines of twai_prebattle.txt, eff = twai_general_effects.json.
    Returns (dict key -> source text, known). known False: no usable file (then the basic two are assumed by the caller)."""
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
                if e.get("effect", "").startswith(ENABLE_PREFIX) and e.get("scope", "this_general").startswith("this_general"):
                    for key in ENABLE.get(e["effect"][len(ENABLE_PREFIX):], []):
                        out.setdefault(key, "trait %s" % k)
        elif l.startswith(side + ".skill="):
            k = l.split("=", 1)[1].strip()
            s = (skills_db.get(k) or {}).get("levels", {})
            # the game does not report the skill level: from level 2 on the ability is there, so it is only a candidate
            for lv in ("2", "3"):
                for e in s.get(lv, []):
                    if e.get("effect", "").startswith(ENABLE_PREFIX):
                        for key in ENABLE.get(e["effect"][len(ENABLE_PREFIX):], []):
                            out.setdefault(key, "skill %s (level unknown)" % k)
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
                        if k.startswith("com_") and isinstance(v, dict):
                            self.info[k] = (v.get("effect_range", 0) or 0, max(0, v.get("recharge_time", 0) or 0),
                                            max(0, v.get("active_time", 0) or 0), v.get("num_uses", -1))
                            self.names[k] = (v.get("name") or k).split("\n")[0]
            except (OSError, ValueError):
                pass
        self.avail = {}        # key -> source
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
        self.sent_log = []     # (tick, unit, key, why) for reports and tests
        self.probe = set()     # keys the data does not give the commander: tried once, the game decides
        self.dir = None        # game folder (crash guard marker files); None in tests
        self.disabled = False
        self.set_assumed()

    # ------------------------------------------------------------------ availability
    def set_assumed(self):
        self.avail = {k: "assumed (no campaign data)" for k in ASSUMED}
        self.known = False
        self.probe = set(ASSUMED)     # sent once until the bridge log shows that the game accepted the key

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
        keys, known = commander_abilities(pb_lines, eff)
        if not known:
            self.set_assumed()
            self.log("General abilities: no usable campaign data, trying %s" % ", ".join(sorted(self.avail)))
            return
        self.known = True
        self.avail = dict(keys)
        self.probe = set()
        for k in ASSUMED:          # the data may be incomplete: the basic two are tried once even when it says no
            if k not in self.avail and not any(x in self.avail for x in NAMES["rally" if k == "com_rally" else "inspire"]):
                self.avail[k] = "probe (the data says no, the game decides)"
                self.probe.add(k)
        self.log("General abilities: %s" % ("; ".join("%s (%s)" % (k, s) for k, s in sorted(self.avail.items()))
                                            or "none"))

    def reach(self, key):
        return max(0.0, (self.info.get(key, (75,))[0] or 75) - REACH_MARGIN_M)

    def ready(self, key, now):
        if key not in self.avail:
            return False
        b = self.bad.get(key)
        if b and (b[0] >= 2 or now - b[1] < BAD_RETRY_S):
            return False
        rng, rech, act, uses = self.info.get(key, (75, 240, 60, 3))
        n = self.used.get(key, 0)
        if key in self.probe and key not in self.confirmed and n >= 1:
            return False        # a probe is sent once; the game's answer decides (report)
        if uses is not None and uses >= 0 and n >= uses:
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
        if not key.startswith("com_"):
            return
        self._clear_try()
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
        for r in list(self.requests):
            k = self.pick(r[0], now)
            if k:
                key, why = k, "ordered by Claude"
                self.requests.remove(r)
                break
            if now - r[1] > REQUEST_WAIT_S:
                self.requests.remove(r)
                self.log("General ability %s ordered by Claude dropped: not ready" % r[0])
        # 2. reflexes
        if key is None:
            key, why = self.reflex(st, tac, foes, g, gp, now)
        if key:
            self._mark_try(key, g["id"], now)
            out.append("o=%s,ability,%s" % (g["id"], key))
            self.used[key] = self.used.get(key, 0) + 1
            self.last[key] = now
            self.last_any = now
            self.sent_log.append((now, g["id"], key, why))
            self.log("General ability: %s %s - %s" % (g["id"], self.names.get(key, key), why))
        return out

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
        foes_near = [e for e in foes if dist(pos(e), gp) <= self.reach("com_war_cry_group")]
        need_cry = len(foes_near) >= CRY_FOES and len(fighting) >= 2
        foe_men = sum(e["men"] for e in foes_near)
        need_banner = len(fighting) >= BANNER_UNITS and fight_men < BANNER_RATIO * max(foe_men, 1)
        r45 = self.reach("com_battle_rhythm")
        need_rhythm = sum(1 for u in fighting if dist(pos(u), gp) <= r45) >= 2
        if need_rally and need_inspire:
            k = self.pick(["com_rally_and_inspire"], now)
            if k:
                return k, "rally and inspire: %s wavering, %d units in melee" % (
                    ",".join(u["id"] for u in wav[:3]) or "routing men %d" % rout_men, len(fighting))
        if need_rally:
            k = self.pick("rally", now)
            if k:
                what = ",".join("%s %d/%d" % (u["id"], u["men"], tac.init_men.get(u["id"], u["men"])) for u in wav[:3])
                return k, "rally: %s" % (what if what else "%d routing men in reach" % rout_men)
        if need_banner:
            k = self.pick("raise_banner", now)
            if k:
                return k, "raise banner: %d units in melee, %d men against %d" % (len(fighting), fight_men, foe_men)
        if need_inspire:
            k = self.pick("inspire", now)
            if k:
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
    def step_spot(self, g, spot, st, tac, foes):
        """Where the general stands instead of `spot` when a wavering unit is just out of reach and it is safe, else None."""
        now = st["tick"]
        if "com_rally" not in self.avail and "com_rally_and_inspire" not in self.avail:
            return None
        if self.pick("rally", now) is None or now - self.step_cool < STEP_COOL_S:
            return None
        if self.step and now - self.step[1] > STEP_MAX_S:
            self.step, self.step_cool = None, now
            return None
        gp = pos(g)
        R = self.reach("com_rally")
        b2b = getattr(tac, "b2b", None)   # B2b (twai_breakuse): own break score 70+ instead of the waver rule
        cand = [u for u in tac.own(st) if u["id"] != g["id"] and R < dist(pos(u), gp) <= STEP_MAX_M
                and (b2b.rally_ok(tac, u, self.wavering(tac, u, foes, now)) if b2b else self.wavering(tac, u, foes, now))]
        if not cand:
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
        if self.step is None or self.step[0] != n["id"]:
            self.step = (n["id"], now)
            self.log("General steps up to %s to rally it (%.0f m from him, spot %.0f/%.0f)" % (n["id"], d, p[0], p[1]))
        return p


# ---------------------------------------------------------------------- files (commander)
def read_prebattle(game_dir, effects_path=None, max_age=1800):
    """(lines of a fresh twai_prebattle.txt or None, effects dict)."""
    eff = {}
    if effects_path:
        try:
            with open(effects_path, "r", encoding="utf-8") as f:
                eff = json.load(f)
        except (OSError, ValueError):
            eff = {}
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
OK_RE = re.compile(r"\] ability ([A-Z]\d+\.\d+) (com_\w+)\s*$")


def parse_log_line(line):
    """(unit, key, ok, text) for a bridge log line about an ability order (refused: every key; accepted: com_*), else None."""
    m = FAIL_RE.search(line)
    if m:
        return m.group(1), m.group(2), False, m.group(3)
    m = OK_RE.search(line)
    if m:
        return m.group(1), m.group(2), True, ""
    return None


class LogTail:
    """Reads new lines of twai_log.txt (the bridge writes the result of every refused order there)."""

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
        out = []
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                data = f.read(size - self.pos)
            self.pos = size
        except OSError:
            return []
        for line in data.decode("utf-8", errors="replace").splitlines():
            r = parse_log_line(line)
            if r:
                out.append(r)
        return out
