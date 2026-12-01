"""test_twai_ovl_gu.py - GU1b: the overlay header shows battle kind and side (German), the feed of twai_general2 carries
them (key "giveup" from twai_giveup.profile). Tests the text builders of twai_overlay, not the window.
Start: python twai_dev\\tests\\test_twai_ovl_gu.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import sys
from types import SimpleNamespace

import twai_general2 as G2
import twai_giveup as GU
import twai_overlay as O

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def fake_cmd(battle, model="sonnet"):
    tac = SimpleNamespace(battle=battle, plan=None, phase="open")
    return SimpleNamespace(backend=SimpleNamespace(model=model, usage=None, tokens=None), latency=None, pending=None,
                           tac=tac, ex=SimpleNamespace(feed_groups=lambda: []))


ST = {"tick": 12}

# 1-2: the feed of the commander carries kind, side and the rule, and is valid json
f = G2.Commander.feed(fake_cmd({"kind": "settlement", "ai": "defender", "battle_type": "settlement_unfortified"}), ST)
g = f.get("giveup") or {}
check("feed has kind/side", g.get("kind") == "settlement" and g.get("side") == "defend" and g.get("known") is True, g)
check("feed is json and has the switch", json.loads(json.dumps(f))["giveup"].get("on") == GU.GIVEUP_ON, f)

# 3: header string format with the commander's source
h = O.head_text(f)
check("header Tactician + Sonnet", h == "TWAI  ·  TACTICIAN + SONNET  ·  SETTLEMENT  ·  DEFENDER", h)

# 4-5: English labels for all 4 kinds x 2 sides
BT = {"field": ("field", "land_normal"), "settlement": ("settlement", "settlement_unfortified"),
      "city": ("siege", "settlement_standard"), "naval": ("naval", "naval_normal")}
want = {("field", "attacker"): "Field  ·  Attacker", ("field", "defender"): "Field  ·  Defender",
        ("settlement", "attacker"): "Settlement  ·  Attacker", ("settlement", "defender"): "Settlement  ·  Defender",
        ("city", "attacker"): "City  ·  Attacker", ("city", "defender"): "City  ·  Defender",
        ("naval", "attacker"): "Naval  ·  Attacker", ("naval", "defender"): "Naval  ·  Defender"}
got = {}
for (kind, ai), w in want.items():
    k, bt = BT[kind]
    fd = G2.Commander.feed(fake_cmd({"kind": k, "ai": ai, "battle_type": bt}), ST)
    got[(kind, ai)] = O.battle_text(fd)
check("8 English labels", all(got[k] == want[k] for k in want), got)
check("no '?' when known", not any("?" in v for v in got.values()), got)

# 6-7: unknown profile marker
fu = G2.Commander.feed(fake_cmd({}), ST)
check("unknown marker", O.battle_text(fu) == "Field?  ·  Defender?", O.battle_text(fu))
check("unknown header", O.head_text(fu).endswith("FIELD?  ·  DEFENDER?"), O.head_text(fu))

# 8-10: old feeds without the key
old = {"phase": "battle", "source": "Tactician + opus", "battle_time": 5, "intent": "x", "groups": []}
check("old feed header", O.head_text(old) == "TWAI  ·  TACTICIAN + OPUS", O.head_text(old))
check("old feed no rule", O.giveup_text(old) == "" and O.battle_text(old) == "", O.giveup_text(old))
check("garbage feed safe", O.battle_text({"giveup": "x"}) == "" and O.giveup_text({"giveup": None}) == ""
      and O.battle_text(None) == "")

# 11-12: give-up rule text, and none with the switch off (kind/side still shown)
gd = {"giveup": {"kind": "settlement", "side": "defend", "bal_max": 20.0, "loss_min": 50.0, "after": "hold",
                 "known": True, "on": True}}
check("rule text", O.giveup_text(gd) == "give up at balance 20 % / losses 50 %: hold", O.giveup_text(gd))
gd["giveup"]["on"] = False
check("switch off: no rule, kind/side stay", O.giveup_text(gd) == "" and
      O.battle_text(gd) == "Settlement  ·  Defender", O.giveup_text(gd))

# 13: withdraw text, tactician alone mode
fw = G2.Commander.feed(fake_cmd({"kind": "field", "ai": "attacker", "battle_type": "land_normal"},
                                model=G2.NoBackend.model), ST)
fw["giveup"]["on"] = True
check("withdraw + tactician alone", O.giveup_text(fw).endswith(": withdraw") and
      O.head_text(fw) == "TWAI  ·  TACTICIAN + TACTICIAN ALONE  ·  FIELD  ·  ATTACKER", (O.giveup_text(fw), O.head_text(fw)))

print("\n%d failures" % len(fails))
sys.exit(len(fails))
