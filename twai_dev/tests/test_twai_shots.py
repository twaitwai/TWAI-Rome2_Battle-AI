"""test_twai_shots.py - SH1 (owner 25.11.): a new battle deletes the photos of the last one in twai_maps, and the
photo series stops once the battle runs (twai_state.txt written after the click): loading screen photos only."""
import _twaipath  # noqa: F401
import os
import sys
import tempfile
import time

import twai_terrain as TT

fails = 0
n = 0


def check(name, ok, info=""):
    global fails, n
    n += 1
    if not ok:
        fails += 1
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  <- %s" % (info,)) if not ok and info != "" else ""))


game = tempfile.mkdtemp(prefix="twai_shots_")
os.environ["TWAI_DATA"] = os.path.join(game, "data")
maps = TT.P.data_path(game, "twai_maps", write=True)
os.makedirs(maps, exist_ok=True)
assert maps.startswith(game), maps   # never the real twai_maps
for name in ("a_fight1.png", "a_fight2.PNG", "b_map.png", "c.jpg", "keep_terrain.json", "keep_prebattle.txt"):
    with open(os.path.join(maps, name), "w") as f:
        f.write("x")

# 1. purge
k = TT.purge_shots(game)
left = sorted(os.listdir(maps))
check("purge deletes every photo (png, PNG, jpg)", k == 4, k)
check("purge keeps json and txt files", left == ["keep_prebattle.txt", "keep_terrain.json"], left)
TT.SHOT_PURGE_ON = False
with open(os.path.join(maps, "d.png"), "w") as f:
    f.write("x")
check("switch off: purge deletes nothing", TT.purge_shots(game) == 0 and os.path.exists(os.path.join(maps, "d.png")))
TT.SHOT_PURGE_ON = True

# 2. battle running
t0 = time.time()
check("no state file: the battle does not run", not TT.battle_running(game, t0))
state = os.path.join(game, "twai_state.txt")
with open(state, "w") as f:
    f.write("tick=1")
os.utime(state, (t0 - 100, t0 - 100))
check("old state file (last battle): the battle does not run yet", not TT.battle_running(game, t0))
os.utime(state, (t0 + 20, t0 + 20))
check("state file written after the click: the battle runs", TT.battle_running(game, t0))
TT.SHOT_STOP_ON = False
check("switch off: never stops", not TT.battle_running(game, t0))
TT.SHOT_STOP_ON = True

# 3. the burst: photos only until the bridge runs, the old photos go first
os.remove(state)
with open(os.path.join(maps, "old_fight3.png"), "w") as f:
    f.write("x")
clock = {"t": t0}
shots = []


def sleep(s):
    clock["t"] += s
    if clock["t"] - t0 > 9.0 and not os.path.exists(state):   # the loading screen ends after 9 s
        with open(state, "w") as f:
            f.write("tick=1")
        os.utime(state, (t0 + 9.5, t0 + 9.5))


def shoot(reason, suffix):
    shots.append(suffix)
    return None   # no photo file needed, take is never asked


res = TT.burst(t0, shoot, lambda *a, **k: False, game, None, clock=lambda: clock["t"], sleep=sleep)
check("burst: the photo of the last battle is gone at the start", not os.path.exists(os.path.join(maps, "old_fight3.png")))
check("burst: photos while the loading screen runs (2, 4.5, 8 s)", shots == ["fight1", "fight2", "fight3"], shots)
check("burst: no photo once the bridge runs (was 16 photos up to 60 s)", len(shots) < len(TT.shot_times()), len(shots))
check("burst ends without a map", res in ("failed", "region"), res)
TT.SHOT_STOP_ON = False
os.remove(state)
clock["t"], shots[:] = t0, []
TT.burst(t0, shoot, lambda *a, **k: False, game, None, clock=lambda: clock["t"], sleep=lambda s: clock.__setitem__("t", clock["t"] + s))
check("switch off: the full series as before", len(shots) == len(TT.shot_times()), len(shots))
TT.SHOT_STOP_ON = True

print("RESULT shots: %s (%d checks, %d errors)" % ("OK" if not fails else "FAILED", n, fails))
sys.exit(fails)
