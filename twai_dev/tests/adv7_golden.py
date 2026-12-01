"""adv7_golden.py - ADV7b/c/p golden texts: answer schema, system prompts and two briefings of the old (per-unit)
Claude interface. With twai_grouporder.ADV7_ON False they must stay byte identical to the files written before the
ADV7 hooks went in (testdata/adv7_golden.json, written 01.12. at HEAD ebe522a).
Another package that changes these texts on purpose rewrites the file:
  set PYTHONHASHSEED=0 && python twai_dev\\tests\\adv7_golden.py --write
Used by test_twai_adv7b.py (briefings), test_twai_adv7c.py (schema) and test_twai_adv7p.py (prompts)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "testdata", "adv7_golden.json")
REGEN = ("golden text differs: if another package changed this text on purpose, rewrite the file: "
         "set PYTHONHASHSEED=0 && python twai_dev\\tests\\adv7_golden.py --write")
START_WHY = ["Battle start: set the battle order (START PLAN DATA)"]
REVIEW_WHY = ["Review (about every 4 minutes)"]
PROMPTS = (("field_normal", "normal", {"kind": "field", "ai": "attacker"}),
           ("field_hard", "hard", {"kind": "field", "ai": "defender"}),
           ("ambush", "normal", {"kind": "ambush", "ai": "attacker"}),
           ("settlement", "normal", {"kind": "settlement", "ai": "defender"}),
           ("siege_def", "normal", {"kind": "siege", "ai": "defender"}),
           ("siege_att", "normal", {"kind": "siege", "ai": "attacker"}))


def schema_tac():
    """A field tactician with two general abilities (as test_twai_s)."""
    import twai_tactics as T
    import twai_scene as SC
    t = T.Tactician(SC.DB)
    t.battle = {"kind": "field", "ai": "attacker", "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
    t.gabil.avail = {"com_rally": "skill", "com_inspire_unit": "skill"}
    t.gabil.known = True
    return t


def schema_text(tac=None):
    import twai_startplan as SP
    return json.dumps(SP.schema(tac or schema_tac()), sort_keys=True)


def prompt_texts():
    import twai_tactics  # noqa: F401  (SN3b reads twai_tactics.STREETNET_ON for its street note)
    import twai_startplan as SP
    code = os.path.dirname(os.path.abspath(SP.__file__))
    return {name: SP.build_system_prompt(level, battle, code)[0] for name, level, battle in PROMPTS}


def scene_commander(build=None, ticks=6, level="easy"):
    """(commander, state) after `ticks` scene ticks (scene 1 by default), the IV3 runner's way."""
    import twai_scene as SC
    import twai_exec as X
    import twai_general2 as G2
    import twai_genfind as GF
    sim, ai_role = (build or SC.scene1)()
    for f in os.listdir(SC.GAME_DIR):
        p = os.path.join(SC.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    SC._write_prebattle(ai_role)
    logs, seq, st = [], 1000, None
    GF.new_battle(SC.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = level
    for _ in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    cmd.sim, cmd.logs = sim, logs
    return cmd, st


def briefings():
    """Start briefing (tick 6) and a review briefing (tick 60) of scene 1."""
    import twai_tactics as T
    was = T.STARTPLAN_ON
    T.STARTPLAN_ON = True
    try:
        cmd, st = scene_commander(ticks=6)
        tac = cmd.tac
        start = tac.briefing(st, START_WHY, None, None, full=True)
        import twai_exec as X
        seq = 5000
        for _ in range(54):
            cmd.sim.step()
            st = X.parse_state(cmd.sim.state_text())
            lines = cmd.tick(st) or []
            if lines:
                seq += 1
                cmd.sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        review = tac.briefing(st, REVIEW_WHY, None, None, full=False)
        return {"start": start, "review": review}
    finally:
        T.STARTPLAN_ON = was


def current():
    out = {"schema": schema_text(), "prompts": prompt_texts()}
    out.update(briefings())
    return out


def load():
    with open(GOLDEN, "r", encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    if os.environ.get("PYTHONHASHSEED") != "0":
        print("set PYTHONHASHSEED=0 first")
        sys.exit(2)
    data = current()
    if "--write" in sys.argv:
        with open(GOLDEN, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=1, sort_keys=True)
        print("written %s" % GOLDEN)
    else:
        print(json.dumps({k: (len(v) if isinstance(v, str) else {a: len(b) for a, b in v.items()})
                          for k, v in data.items()}))
