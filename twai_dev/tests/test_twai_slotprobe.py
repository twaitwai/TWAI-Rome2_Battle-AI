"""LND1 fix 13.12. (owner test only): beach slot probe twai_slotprobe. Output PASS/FAIL per check, exit code = failures."""
import _twaipath  # noqa: F401  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
import tempfile
import types

import twai_slotprobe as SLP  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def mk(d):
    logs = []
    tac = types.SimpleNamespace(log=logs.append)
    return types.SimpleNamespace(tac=tac, dir=d), logs


def st(tick, ships, phase="battle"):
    units = [dict(id=i, side="A", kind=k, x=x, z=z, men=80, moving=True) for i, k, x, z in ships]
    units.append(dict(id="E1.1", side="E", kind="inf", x=0.0, z=0.0, men=100, moving=False))
    return {"tick": tick, "phase": phase, "units": units}


SH = [("A1.16", "ship", -290.0, 220.0), ("A1.17", "ship", -339.0, 177.0)]
OUT = ["o=A1.16,move,1.0,2.0,run", "o=A1.1,move,5.0,5.0,run"]
old_appdata = os.environ.get("APPDATA")
with tempfile.TemporaryDirectory() as d:
    os.environ["APPDATA"] = d   # no exchange folder file from this PC
    cmd, logs = mk(d)
    check("no file: out unchanged", SLP.apply(cmd, st(10, SH), list(OUT)) == OUT)
    check("no file: no state", "_slotp" not in cmd.tac.__dict__)
    open(os.path.join(d, SLP.SLOT_PROBE_FILE), "w").close()
    cmd, logs = mk(d)
    check("deploy phase: nothing", SLP.apply(cmd, st(10, SH, "deploy"), list(OUT)) == OUT)
    o = SLP.apply(cmd, st(10, SH), list(OUT))
    check("start: the tactician line of A1.16 is dropped", "o=A1.16,move,1.0,2.0,run" not in o, o)
    check("start: land unit line stays", "o=A1.1,move,5.0,5.0,run" in o, o)
    mv = [l for l in o if ",move," in l and l.startswith(("o=A1.16", "o=A1.17"))]
    check("start: one slot move per ship", len(mv) == 2, mv)
    slots = set(l.split(",", 2)[2] for l in mv)
    check("start: two different slots", len(slots) == 2, mv)
    check("start: the moves go to player slots", all(tuple(float(v) for v in l.split(",")[2:4]) in SLP.SLOTS for l in mv), mv)
    o2 = SLP.apply(cmd, st(11, SH), list(OUT))
    check("next tick: no new slot line, other lines for it dropped", not any(l.startswith("o=A1.16") for l in o2), o2)
    o3 = SLP.apply(cmd, st(10 + SLP.SLOT_RESEND_S, SH), list(OUT))
    check("standing still: the same move once more", any(l.startswith("o=A1.16,move") for l in o3), o3)
    landed = [("A1.16", "inf", 40.0, 910.0), ("A1.17", "ship", -339.0, 177.0)]
    SLP.apply(cmd, st(40, landed), list(OUT))
    check("flip logged as LANDED", any("A1.16 LANDED" in x for x in logs), logs[-3:])
    o4 = SLP.apply(cmd, st(41, landed), list(OUT))
    check("after the flip the TWAI line of A1.16 passes again", "o=A1.16,move,1.0,2.0,run" in o4, o4)
    o5 = SLP.apply(cmd, st(10 + SLP.SLOT_PROBE_S + 1, landed), list(OUT))
    check("after the probe time A1.17 is back to TWAI", any("A1.17 did not land" in x for x in logs), logs[-2:])
    far = [("A1.16", "ship", 9000.0, -9000.0)]
    cmd2, logs2 = mk(d)
    check("other map: out unchanged", SLP.apply(cmd2, st(10, far), list(OUT)) == OUT)
    check("other map: logged off", any("not on this map" in x for x in logs2), logs2)
    bad = types.SimpleNamespace(tac=types.SimpleNamespace(log=lambda m: None), dir=d)
    check("never raises on a broken state", SLP.apply(bad, {"tick": 10}, list(OUT)) == OUT)
if old_appdata is None:
    os.environ.pop("APPDATA", None)
else:
    os.environ["APPDATA"] = old_appdata
print("RESULT slotprobe: %d failures" % len(fails))
sys.exit(len(fails))
