"""Offline tests for twai_terrain.py (calibration, text map, wiring into the General). Start: python test_twai_terrain.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json, os, shutil, tempfile, time
import twai_terrain as tt
from twai_exec import parse_state
from twai_sim import standard_battle
from twai_general import General, RuleBackend

failed = []
def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + (("  " + str(info)) if info and not ok else ""))
    if not ok: failed.append(name)

HERE = os.path.dirname(os.path.abspath(__file__))
ter = json.load(open(os.path.join(HERE, "testtools", "sample_terrain.json")))
st = parse_state(standard_battle().state_text())   # player (E) at z=+300, AI (A) at z=-300

frame, why = tt.calibrate(ter, st)
check("calibration: works", frame is not None, why)
print("  ", why)
px, pz = frame.to_game(2, 12)
E = [u for u in st["units"] if u["side"] == "E"]
ex_, ez_ = sum(u["x"] for u in E) / len(E), sum(u["z"] for u in E) / len(E)
# since 2026-11-05 the rotation is rounded to 90 degrees: the marker then lies only roughly on the centre
check("calibration: player marker near the centre of the player army", abs(px - ex_) < 25 and abs(pz - ez_) < 25, (px, pz, ex_, ez_))
fr2, why2 = tt.calibrate(ter, st, {"rotation_snap_deg": 0})
qx, qz = fr2.to_game(2, 12)
check("calibration without rounding: player marker exact", abs(qx - ex_) < 1 and abs(qz - ez_) < 1, (qx, qz, ex_, ez_))
r, c = frame.to_cell(px, pz)
check("calibration: there and back", abs(r - 2) < 0.01 and abs(c - 12) < 0.01, (r, c))
wx, wz = frame.to_game(6, 6)
check("calibration: forest in the north west", wx < -100 and wz > 100, (wx, wz))
check("calibration: scale plausible", 20 < frame.cell_m < 45, frame.cell_m)
txt = tt.render(ter, frame)
check("text: contains map and hills", "TERRAIN MAP" in txt and "Top at" in txt and "bridge at" in txt)
print(txt[:1500])

# Mirroring and fixed calibration
f2, why2 = tt.calibrate(ter, st, {"mirror": True})
wx2, wz2 = f2.to_game(6, 6)
check("mirroring: the forest changes side", (wx2 > 0) != (wx > 0) or (wz2 > 0) != (wz > 0), (wx2, wz2))
f3, why3 = tt.calibrate(ter, st, {"a": [0, 30], "b": [0, 0]})
check("fixed calibration", f3 is not None and "fixed" in why3)

# Markers unclear -> no map
amb = dict(ter, armies=[dict(m, side="unknown") for m in ter["armies"]])
f4, why4 = tt.calibrate(amb, st)
check("unclear markers: no calibration", f4 is None, why4)
f5, why5 = tt.calibrate(amb, st, {"player_colors": ["blue"]})
check("unclear markers with player colour from the file", f5 is not None, why5)

# newest_map and terrain_text with a game folder
gd = tempfile.mkdtemp()
os.environ["TWAI_DATA"] = os.path.join(gd, "twai", "data")   # temp game folder keeps its own data folder (else twai_mod\data wins)
os.makedirs(os.path.join(gd, "twai_maps"))
shutil.copy(os.path.join(HERE, "testtools", "sample_terrain.json"), os.path.join(gd, "twai_maps", "x_terrain.json"))
check("terrain_text: delivers the map", (tt.terrain_text(gd, st, lambda s: None) or "").startswith("TERRAIN MAP"))
old = time.time() - 3600
os.utime(os.path.join(gd, "twai_maps", "x_terrain.json"), (old, old))
check("terrain_text: old map ignored", tt.terrain_text(gd, st, lambda s: None) is None)

# The General sends the map in the first message
sent = []
class Spy(RuleBackend):
    def ask(self, text, timeout=None):
        sent.append(text); return super().ask(text, timeout)
os.utime(os.path.join(gd, "twai_maps", "x_terrain.json"), None)
gen = General(Spy(), "normal", lambda s: None, sync=True, terrain=lambda s: tt.terrain_text(gd, s, lambda x: None))
sim = standard_battle()
for _ in range(20):
    sim.step(); s = parse_state(sim.state_text()); gen.tick(s)
check("general: map in the first message", sent and "TERRAIN MAP" in sent[0], sent[0][:200] if sent else "")
check("general: not again later", len(sent) > 1 and all("TERRAIN MAP" not in t for t in sent[1:]), len(sent))

# The map comes later (photo only on the click on Attack): it goes to Claude with the next plan
sent.clear()
late = {"ready": False}
def late_map(s, quiet=False):
    return tt.terrain_text(gd, s, lambda x: None, None, quiet) if late["ready"] else None
gen2 = General(Spy(), "normal", lambda s: None, sync=True, terrain=late_map)
sim2 = standard_battle()
for i in range(400):
    sim2.step(); s2 = parse_state(sim2.state_text()); gen2.tick(s2)
    if len(sent) >= 2 and not late["ready"]:
        late["ready"] = True
with_map = [i for i, t in enumerate(sent) if "TERRAIN MAP" in t]
check("general: late map sent exactly once afterwards", len(with_map) == 1 and with_map[0] >= 2, with_map)
check("general: first plan without a map says so", "No terrain map yet" in sent[0])

# an old map from before the last click on Attack does not count
with open(os.path.join(gd, "twai_fight.txt"), "w") as f:
    f.write("time=1\nend\n")
old = time.time() - 120
os.utime(os.path.join(gd, "twai_maps", "x_terrain.json"), (old, old))
check("terrain_text: map from before the click ignored", tt.terrain_text(gd, st, lambda s: None) is None)

print("\n%d checks FAILED" % len(failed) if failed else "\nall checks passed")
