"""test_twai_cr1.py - CR1: Claude's rule lines follow the owner decisions on missile cavalry and the siege defence
(twai_dev/docs/Entscheidungen_MissileCav.md, 19.11.). Checks the prompt files (sent lines) and the SALLY line of
Tactician.sally_text with SD1 on and off. Start: python twai_dev\\tests\\test_twai_cr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_startplan as SP
import twai_stayin as SD
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def text(fn):
    with open(os.path.join(MOD_CODE, fn), "r", encoding="utf-8") as f:
        return f.read()


def sent(fn):
    return "\n".join(SP.prompt_lines(os.path.join(MOD_CODE, fn)))


OLD_TURN = "so they turn and fight it"
OLD_SALLY = "1 to 2 missile units with 1 to 2 infantry"

# --- missile cavalry (S5, SV1, C9) ---
rc = sent("rules_common.md")
check("rules_common: old 'turn and fight' line is gone", OLD_TURN not in text("rules_common.md"))
check("rules_common: missile cavalry skirmishes and evades by itself (sent)",
      "skirmish by themselves" in rc and "You need not order them to evade" in rc, rc[:200])
check("rules_common: ammunition 0 = melee cavalry", "with ammunition 0 they are melee cavalry" in rc)
check("rules.md: old 'turn and fight' line is gone", OLD_TURN not in text("rules.md"))
check("rules.md: same skirmish line as rules_common", "You need not order them to evade" in text("rules.md"))

# --- field strategy (G1, C5, R1, F1, F2) ---
sf = sent("strategy_field.md")
check("strategy_field: javelin cavalry no longer charges E1.1 by itself",
      "javelin cavalry charges him first" not in sf)
check("strategy_field: javelin cavalry on E1.1 by task, it throws", "it throws from about 70 m, it does not charge" in sf)
check("strategy_field: no cavalry as passive escort (G1, G2)", "Never make a cavalry unit a passive escort" in sf
      and "only when he is attacked or in danger" in sf)
check("strategy_field: fire targets and no duel with a stronger missile unit (F1, F2)",
      "enemies in melee with your units" in sf and "never a stronger missile unit in a duel" in sf)
check("strategy_field: cavalry on cavalry only with superiority (C5)", "only with superiority" in sf)
check("strategy_field: chase routers when nothing better (R1)", "after his routing units, spears and pikes too" in sf)
check("strategy_field: hammer chaser line knows javelin cavalry evades", "javelin cavalry evades a chaser instead" in sf)

# --- siege defence (W1, W1a, W2) ---
for fn in ("strategy_siege_def.md", "strategy.md"):
    s = sent(fn)
    check("%s: old sally offer is gone" % fn, OLD_SALLY not in text(fn) and "send your cavalry out to destroy" not in s)
    check("%s: nobody leaves the town, only the general hunt (W1a)" % fn,
          "Nobody leaves the town" in s and "within 80 m of him" in s and "1.5 times him" in s)


class Stub(object):
    """Only what sally_text needs: the cavalry balance (own power, enemy power, enemy cavalry units)."""
    def cav_balance(self, st):
        return 300.0, 100.0, 2


sd_was = SD.SD1_ON
try:
    SD.SD1_ON = True
    on = T.Tactician.sally_text(Stub(), {})
    check("sally_text SD1 on: no sally offer for foot or missile units",
          "may go out" not in on and "missile units" not in on and "foot never steps outside" in on, on)
    check("sally_text SD1 on: W1a numbers from twai_stayin",
          ("%.0f m" % SD.SD1_HELP_M) in on and ("%.1f times" % SD.SD1_HUNT_RATIO) in on, on)
    SD.SD1_ON = False
    off = T.Tactician.sally_text(Stub(), {})
    check("sally_text SD1 off: the old cavalry balance line", "ratio" in off and "may go out" in off, off)
finally:
    SD.SD1_ON = sd_was

if fails:
    print("RESULT cr1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cr1: OK (0 errors)")
