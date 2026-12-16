"""SO1: a sally out on a field map is a field battle (owner 2026-11-12, session 20261112_154020).

The campaign script writes the pending battle before the battle (twai_prebattle.txt). When the player attacks a
settlement and the garrison sallies out, that file still says pb.seige_battle=true, battle_type settlement_*,
defender in_settlement=true, and there is no sally flag. The battle is then fought on an open field map. Without this
check twai_tactics.battle_kind() says "siege", the start plan uses strategy_siege_def.md and the give-up profile is
"settlement defend" (hold).

check() looks at the battlefield itself and switches tac.battle to a field battle (SO1R_ON: the campaign role stays, else the AI attacks) when ALL hold:
  1. the campaign kind is siege or settlement (not naval, not field, not already switched),
  2. no city map: tac.city is None and no *_city.json of this battle in twai_maps,
  3. the map evaluation after the click on Attack is not running any more (city lookup done),
  4. no fresh building evidence: no b= lines in the state and twai_stadt_ziele.txt missing or older than
     twai_prebattle.txt (or than the battle start),
  5. the terrain map (pass 2), if there is one, shows no settlement features (village/gate/tower/plaza/breach points,
     wall, gate, plaza or street cells, or at least SETTLE_HOUSE_CELLS building cells).
The original fields of tac.battle stay; kind "field", ai as in the campaign (SO1R_ON; old flip: "attacker"), battle_type "land_sally" (so that twai_giveup
picks the field profile), sally True, campaign_type and campaign_kind keep what the campaign said.
Hook: twai_general2.Commander.so1 (deployment and every tick until decided). Switch FIELD_CHECK_ON.
Risk: a real village whose city map is missing and whose terrain map shows no houses is read as a field battle.

SO1b (game test 20261130_151845 battle 3, switch SO1B_ON): the stand-off breaker twai_standoff (also "SO1") writes its
own dict into tac._so1 every tick, so check() returned at once and a sally on open ground stayed a siege. The decision
now lives in tac._sally_check (decision()), the check goes on after the battle start until decided and logs why it is
still undecided ("SO1b: ..."). A sally found on open ground is marked sally_field: open_sally() lets the field gates
take it as a plain field battle (twai_localplan.plain_field: CMD1-9 helpers, DD2, GH2, TWO1, DEF2, LV1, TERR2b;
twai_javgeneral.gate: JG1; twai_battlemap.choose: TERR2 map). Owner 15.12.: the roles do NOT swap, the campaign attacker stays the attacker (SO1R_ON).
"""
import os
import time

import twai_cityfp as CFP    # CFP1: the game's building list is settlement evidence
import twai_sallyfix as SF     # SO2: a city map that PB1 only guessed from the deployment is no settlement evidence
import twai_village as VL      # VIL1b: a sure village map pick is settlement evidence (also at level easy)

FIELD_CHECK_ON = True          # SO1: built ON for the owner's game test (12.11.)
RECHECK_S = 2.0                # undecided (map evaluation still running): look again after this many seconds
SETTLE_HOUSE_CELLS = 6         # terrain pass 2: this many "buildings" cells mean a settlement
SETTLE_POINTS = ("village", "gate", "tower", "plaza", "breach")
SETTLE_CHARS = "SPMD"          # street, plaza, wall, gate cells (legend twai_map_legend.json)
HOUSE_CHAR = "H"
CITY_KINDS = ("siege", "settlement")
REASON = "battle type corrected: sally out, field battle"
SO1B_ON = True                 # SO1b (owner 17.11.: new switches on): own decision attribute, undecided reason, field rules
SO1R_ON = True                 # SO1 fix 15.12. (owner): a sally keeps the campaign role, no attacker/defender swap
SALLY_ATTR = "_sally_check"    # SO1b: "kept" or "field" (twai_standoff owns tac._so1)
UNDECIDED_LOG_S = 20.0         # SO1b: an unchanged undecided reason is logged again after this many seconds


def decision(tac):
    """The sally check decision of this battle: "kept", "field" or None while undecided."""
    v = getattr(tac, SALLY_ATTR if SO1B_ON else "_so1", None)
    return v if isinstance(v, str) else None


def _decided(tac):
    return getattr(tac, SALLY_ATTR if SO1B_ON else "_so1", None) is not None


def _decide(tac, value):
    setattr(tac, SALLY_ATTR if SO1B_ON else "_so1", value)


def open_sally(b):
    """SO1b: True for a sally out the check found on open ground (tac or tac.battle): every field rule applies."""
    if not SO1B_ON:
        return False
    b = b if isinstance(b, dict) else getattr(b, "battle", None)
    return isinstance(b, dict) and b.get("kind") == "field" and bool(b.get("sally_field"))


def _undecided(tac, log, why, now):
    """SO1b: one log line per undecided reason (again after UNDECIDED_LOG_S)."""
    if not SO1B_ON:
        return
    m = tac.__dict__.setdefault("_sally_wait", {})
    if m.get("why") != why or now - m.get("t", -1e9) >= UNDECIDED_LOG_S:
        m.update(why=why, t=now)
        _say(tac, log, "SO1b: sally check undecided (%s): looks again in %.0f s" % (why, RECHECK_S))


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except (OSError, TypeError):
        return None


def terrain_settlement(ter):
    """Description of the settlement features in a terrain pass 2 result (dict), or None for open ground."""
    if not isinstance(ter, dict):
        return None
    pts = [p.get("kind") for p in ter.get("points") or [] if isinstance(p, dict) and p.get("kind") in SETTLE_POINTS]
    if pts:
        return "map points " + ", ".join(sorted(set(pts)))
    rows = [r for r in ter.get("terrain") or [] if isinstance(r, str)]
    special = sum(sum(r.count(c) for c in SETTLE_CHARS) for r in rows)
    if special:
        return "%d street, plaza, wall or gate cells on the map" % special
    houses = sum(r.count(HOUSE_CHAR) for r in rows)
    if houses >= SETTLE_HOUSE_CELLS:
        return "%d building cells on the map" % houses
    return None


def fresh_buildings(game_dir, st=None, t0=None):
    """Description of fresh building evidence for this battle, or None: b= lines in the state, or
    twai_stadt_ziele.txt not older than twai_prebattle.txt (else than the battle start t0)."""
    if st and st.get("buildings"):
        return "%d buildings in the state (b= lines)" % len(st["buildings"])
    if not game_dir:
        return None
    sz = _mtime(os.path.join(game_dir, "twai_stadt_ziele.txt"))
    if sz is None:
        return None
    ref = _mtime(os.path.join(game_dir, "twai_prebattle.txt"))
    if ref is None:
        ref = t0
    if ref is None or sz >= ref - 1.0:
        return "twai_stadt_ziele.txt written for this battle"
    return None


def city_map(tac, game_dir):
    """Description of a city map for this battle, or None."""
    if getattr(tac, "city", None) is not None:
        return "city map loaded"
    if not game_dir:
        return None
    try:
        import twai_terrain
        if twai_terrain.newest_map(game_dir, pattern="*_city.json"):
            return "city map file of this battle in twai_maps"
    except Exception:  # noqa
        return None
    return None


def lookup_pending(game_dir, now=None):
    """True while the map evaluation after the click on Attack still runs (a city map may still come)."""
    if not game_dir:
        return False
    try:
        import twai_terrain
        return bool(twai_terrain.map_pending(game_dir, now))
    except Exception:  # noqa
        return False


def newest_terrain(game_dir):
    """The terrain pass 2 result of this battle (twai_terrain.newest_map), or None."""
    if not game_dir:
        return None
    try:
        import twai_terrain
        return twai_terrain.newest_map(game_dir)
    except Exception:  # noqa
        return None


def as_field(battle):
    """tac.battle as a field battle; the original fields stay. With SO1R_ON the campaign role stays (the attacker of the
    campaign map attacks on the open field too, owner 15.12.), else the old flip (AI defended -> AI attacks)."""
    b = dict(battle or {})
    bt = b.get("battle_type") or "-"
    night = " Night battle." if "Night battle." in str(b.get("text") or "") else ""
    if SO1R_ON:
        ai = b.get("ai") or "attacker"       # SO1 fix 15.12.: a sally keeps the campaign role, only the ground is open
    else:
        ai = "defender" if b.get("ai") == "attacker" else "attacker"   # old flip: AI defended -> AI attacks, and vice versa
    b.update({"campaign_kind": b.get("kind"), "campaign_type": bt, "campaign_ai": b.get("ai"),
              "kind": "field", "ai": ai, "battle_type": "land_sally", "sally": True, "sally_field": SO1B_ON,
              "text": "BATTLE TYPE FIELD (sally out: campaign said settlement, battlefield is open ground); you "
                      + ("attack" if ai == "attacker" else "defend") + night})
    return b


def _say(tac, log, text):
    fn = log or getattr(tac, "log", None)
    if fn:
        try:
            fn(text)
        except Exception:  # noqa
            pass


def check(tac, terrain_json=None, st=None, game_dir=None, log=None, now=None, pending=None, t0=None):
    """SO1 check (see the module text). True only in the call that switched tac.battle to a field battle.
    pending: None = ask twai_terrain.map_pending; terrain_json: None = the newest terrain map of this battle."""
    if not FIELD_CHECK_ON or _decided(tac):
        return False
    b = getattr(tac, "battle", None)
    if not b or b.get("kind") not in CITY_KINDS or b.get("sally"):
        return False
    now = time.time() if now is None else now
    if now < getattr(tac, "_so1_next", 0.0):
        return False
    tac._so1_next = now + RECHECK_S
    game_dir = game_dir or getattr(tac, "game_dir", None)
    bt = b.get("battle_type") or "-"
    guess = SF.SALLYFIX_ON and SF.weak_guess(tac)   # SO2: a city map PB1 only guessed is no settlement evidence
    if guess:
        bt, t0 = SF.prepare(tac, bt, t0, now, lambda s: _say(tac, log, s))
    why = city_map(None if guess else tac, game_dir) or fresh_buildings(game_dir, st, t0)
    if why is None and VL.VIL1B_ON:          # VIL1b: a sure village map pick is settlement evidence
        why = VL.so1_evidence(tac, st, now)
        if why == VL.PENDING:
            _undecided(tac, log, "the village map pick is still to come", now)
            return False                     # the village map pick is still to come: look again later
    if why is None:                          # CFP1: a siege never becomes a field battle while its city is looked up
        why = CFP.so1_evidence(tac, game_dir)
        if why == CFP.PENDING:
            _undecided(tac, log, "the city map search in the game's buildings still runs", now)
            return False
    if why is None:
        if lookup_pending(game_dir, now) if pending is None else pending:
            _undecided(tac, log, "the map evaluation still runs, a city map may come", now)
            return False                     # a city map may still come: look again later
        ter = terrain_json if terrain_json is not None else newest_terrain(game_dir)
        why = (guess and SF.no_open_map(tac, ter, now)) or terrain_settlement(ter)
    if why is not None:
        _decide(tac, "kept")
        _say(tac, log, "Sally check: campaign said %s, battlefield has a settlement (%s): battle type stays" % (bt, why))
        return False
    _decide(tac, "field")
    tac.battle = as_field(b)
    if guess:
        SF.drop_city(tac, game_dir, lambda s: _say(tac, log, s))   # SO2: guessed city map and siege mode go
    _say(tac, log, "Sally out: campaign said %s, battlefield is open ground (no city map, no buildings): field battle, "
                   "AI %s%s" % (bt, "attacks" if tac.battle.get("ai") == "attacker" else "defends",
                               " (SO1 fix: the campaign role stays)" if SO1R_ON else ""))
    _say(tac, log, tac.battle["text"])
    try:
        import twai_giveup as GU
        p = GU.profile(tac)                 # the cache key (kind, ai, battle_type) changed: recomputed
        _say(tac, log, GU.text(p) if GU.GIVEUP_ON else "Give-up profile: switch GIVEUP_ON off (old hopeless rules)")
    except Exception as e:  # noqa
        _say(tac, log, "Sally out: give-up profile not recomputed: %s" % e)
    return True
