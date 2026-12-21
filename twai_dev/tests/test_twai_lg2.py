"""test_twai_lg2.py - LG2 (owner game test 20261221_195615): TWAI takes back a unit that climbed with the game AI and stands
inside the walls. A1.2 stood 328 s inside 7 m from the wall and A1.3 was walked about 120 m into the city by the game AI, TWAI
took neither back (is_up needs 8 m above the ground nearby, here a climbed unit is 3 to 5 m above it; LG1 keep() skips the
job). Replays the three units of that test from the session's height log (sparse) and trace log (every 5 s) with a wall line
built from the dock pieces of the log, plus synthetic cases, the hook in twai_siege._update_job and the switch.
Start: python twai_dev\\tests\\test_twai_lg2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

import twai_ladback as LB
import twai_siege as SG

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# wall line of the owner test: x of the wall piece by z (docking pieces 28098, 28077, 28116, 28120, 28079 of the log), the
# army comes from the east, the city lies at smaller x
WALL = [(-543.0, 19.0), (-504.0, 25.0), (-464.0, 32.0), (-346.0, 52.0), (-307.0, 58.0)]


def wall_x(z):
    if z <= WALL[0][0]:
        return WALL[0][1]
    for (z0, x0), (z1, x1) in zip(WALL, WALL[1:]):
        if z <= z1:
            return x0 + (x1 - x0) * (z - z0) / (z1 - z0)
    return WALL[-1][1]


class City:
    flicker = False      # worst case at the wall foot: is_inside says True there

    def is_inside(self, x, z):
        return True if self.flicker and abs(x - wall_x(z)) < 6.0 else x < wall_x(z) - 3.0

    def wall_dist(self, x, z):
        return abs(x - wall_x(z))


class Tac:
    def __init__(self):
        self.logs, self.city, self.siege_motion = [], City(), SG.Motion()

    def log(self, s):
        self.logs.append(s)

    ground = "wall"      # "wall": 711.7 outside the walls, 716.7 inside (this map); a number: that ground; None: no sample

    def ground_at(self, x, z):
        if self.ground == "wall":
            return 716.7 if self.city.is_inside(x, z) else 711.7
        return self.ground

    def elevated(self, u):
        return False        # as in the test: a climbed unit is not 8 m above the ground nearby


class SA:
    def __init__(self):
        self.tac = Tac()


def replay(series, uid="A1.2", sa=None, **jkw):
    """Feeds (tick, x, z, alt) samples in order; returns the first tick LG2 says 'take it back' (None: never)."""
    sa = sa or SA()
    j = {"what": "wall piece", "k": 28077, "game": 1, "since": 1}
    j.update(jkw)
    for t, x, z, a in series:
        u = {"id": uid, "x": x, "z": z, "alt": a}
        sa.tac.siege_motion.update({"tick": t, "units": [u]})
        if LB.inside(sa, j, u, t):
            return t
    return None


# the sparse height log (all units, both sides, a line when a unit changed) of the owner test
H_A12 = [(381, 52.4, -494.1, 711.7), (385, 37.3, -495.3, 719.1), (389, 51.0, -496.4, 711.7), (392, 26.6, -493.9, 711.7),
         (418, 22.8, -490.6, 715.7), (440, 19.3, -494.4, 716.7), (470, 19.4, -497.7, 716.7)]
H_A13 = [(399, 83.7, -315.7, 711.7), (408, 68.9, -307.0, 719.1), (412, 80.4, -310.0, 711.7), (414, 58.6, -305.5, 711.7),
         (444, 58.2, -301.1, 711.7), (452, 63.6, -305.1, 721.8), (481, 66.3, -311.7, 711.7), (486, 72.9, -331.5, 711.7),
         (488, 56.7, -300.3, 711.8), (491, 50.9, -295.2, 716.7), (493, 47.2, -289.6, 716.7), (495, 44.0, -284.5, 716.7)]
H_A16 = [(381, 56.9, -455.5, 711.7), (388, 43.9, -456.1, 722.3), (392, 52.6, -456.4, 711.7), (394, 33.2, -455.3, 711.6),
         (400, 43.8, -456.0, 722.3), (402, 50.3, -456.6, 711.7), (419, 48.3, -461.2, 711.7), (426, 46.1, -466.8, 711.7),
         (428, 32.0, -454.0, 711.6), (458, 29.6, -454.5, 712.5)]
# the trace log (one line per unit every 5 s)
T_A12 = [(384, 52, -496, 711.7), (389, 51, -496, 711.7), (394, 25, -493, 712.4), (399, 25, -492, 712.3), (404, 25, -491, 713.4),
         (409, 24, -490, 714.6), (414, 23, -491, 715.4), (419, 23, -490, 715.9), (424, 22, -491, 716.1), (429, 19, -493, 716.7),
         (434, 20, -493, 716.7)]
T_A13 = [(399, 84, -316, 711.7), (404, 83, -313, 711.7), (409, 69, -307, 719.1), (414, 59, -306, 711.7), (419, 58, -307, 711.7),
         (424, 58, -307, 711.7), (429, 57, -304, 711.7), (434, 57, -302, 711.7), (439, 58, -302, 711.7), (444, 58, -301, 711.7),
         (449, 58, -301, 711.7), (454, 63, -305, 721.8), (459, 63, -305, 721.8), (464, 60, -303, 719.7), (469, 60, -306, 719.7)]
T_A16 = [(384, 56, -456, 711.7), (389, 44, -456, 719.0), (394, 33, -455, 711.6), (399, 32, -454, 711.6), (404, 52, -457, 711.7),
         (409, 50, -460, 711.7), (414, 49, -461, 711.7), (419, 48, -461, 711.7), (424, 46, -464, 711.7), (429, 30, -454, 711.8),
         (434, 30, -454, 712.0), (439, 30, -454, 712.5), (444, 30, -454, 712.1), (449, 30, -454, 712.1), (454, 30, -454, 712.6)]

# ---------------------------------------------------------------- A. replay of the owner test
check("A1 A1.2 (height log): inside and 4 m up at tick 418, again at 440: taken back at 440", replay(H_A12) == 440, replay(H_A12))
check("A2 A1.3 (height log): the single deck sample at 452 does not count, taken back at 493 inside the city",
      replay(H_A13, "A1.3", k=28079) == 493, replay(H_A13, "A1.3", k=28079))
r = replay(H_A16, "A1.6", k=28116)
check("A3 A1.6 at the wall foot (33,-455) h 711.6 and its two single deck samples (722.3) never count", r is None, r)
City.flicker = True
r = replay(H_A16 + [(t, 30.0, -454.0, 711.8) for t in range(470, 520, 2)], "A1.6", k=28116)
City.flicker = False
check("A4 ... also when is_inside flickers True at the wall foot (no rise, no take-back)", r is None, r)
check("A5 trace log (5 s samples): A1.2 is taken back at tick 419 (second sample inside and 3 m up)", replay(T_A12) == 419, replay(T_A12))
check("A6 trace log: A1.3 stands on the tower deck 454 and 459 (721.8 at the wall): taken back at the second sample, 459",
      replay(T_A13, "A1.3", k=28079) == 459, replay(T_A13, "A1.3", k=28079))
check("A7 trace log: the deck flicker of A1.3 at 409 (719.1, one sample) alone never counts",
      replay(T_A13[:11], "A1.3", k=28079) is None)
check("A8 trace log: A1.6 with its single deck sample at 389 and then 711.6 to 712.6 never counts",
      replay(T_A16, "A1.6", k=28116) is None)

# ---------------------------------------------------------------- B. synthetic cases
sa = SA()
j = {"what": "wall piece", "k": 1, "game": 5}
u = {"id": "A1.9", "x": 20.0, "z": -495.0, "alt": 711.7}
sa.tac.siege_motion.update({"tick": 10, "units": [u]})
LB.inside(sa, j, u, 10)
u2 = dict(u, alt=716.7)
check("B1 the same tick asked twice counts once (n stays 1), the second tick counts",
      not LB.inside(sa, j, u2, 11) and not LB.inside(sa, j, u2, 11) and LB.inside(sa, j, u2, 12), j.get("lg2"))
check("B2 one log line LG2, naming the unit",
      sum(s == "LG2: A1.9 climbed with the game AI and stands inside: TWAI takes it back" for s in sa.tac.logs) == 1
      and (LB.inside(sa, j, u2, 13) and sum("LG2: " in s for s in sa.tac.logs) == 1), sa.tac.logs)
j = {"what": "wall piece", "k": 1}
check("B3 a job TWAI drives (no game) is left to is_up", replay(H_A12, "A1.2", sa=None, game=None) is None)
check("B4 a gate job of the game AI is left alone", replay(H_A12, "A1.2", what="gate") is None)
check("B5 a unit without a height reading resets the count", replay([(1, 25, -500, 711.7), (2, 22, -490, 716.7),
                                                                       (3, 22, -490, None), (4, 22, -490, 716.7)]) is None)
sa = SA()
check("B6 one sample up, one down, one up: the count starts again, the fifth sample fires",
      replay([(1, 25, -500, 711.7), (2, 22, -490, 716.7), (3, 40, -490, 711.7), (4, 22, -490, 716.7), (5, 22, -490, 716.7)],
             sa=sa) == 5)
check("B7 a rise of 2.5 m is no climb", replay([(1, 25, -500, 711.7), (2, 22, -490, 714.2), (3, 22, -490, 714.2),
                                                 (4, 22, -490, 714.2)]) is None)
check("B8 up 5 m but outside, over 25 m from the wall line (a hill): no take-back",
      replay([(1, 200, -500, 711.7), (2, 120, -500, 716.7), (3, 120, -500, 716.7), (4, 120, -500, 716.7)]) is None)
slow = [(t, 60.0, -500.0, 711.7) for t in range(1, 4)] + [(t, 60.0, -500.0, 714.0) for t in range(4, 49)]
slow += [(49, 20.0, -495.0, 716.7), (50, 20.0, -495.0, 716.7)]
check("B9 the job's own memory keeps the lowest height after the 40 samples of the siege motion forgot it (2.7 m left there)",
      replay(slow) == 50, replay(slow))
LB.LG2_ON = False
check("B10 switch off: never", replay(H_A12) is None)
LB.LG2_ON = True
check("B11 a broken siege object does not raise", LB.inside(object(), {"game": 1, "what": "wall piece"}, {"id": "x", "alt": 1.0}, 3) is False)

# ---------------------------------------------------------------- B2. hill: the army deploys lower than the wall foot
def slope(ground):
    sa = SA()
    sa.tac.ground = ground
    # deployed at 700, walks up the slope to the wall foot outside (x 40, wall at 32): 710 to 711
    ser = [(t, 150.0 - 3.0 * t, -464.0, 700.0 + 0.3 * t) for t in range(1, 30)]
    ser += [(t, 40.0, -464.0, 710.0) for t in range(30, 40)]
    return replay(ser, sa=sa, k=28116)


check("D1 hill: a unit that only walked up the slope to the wall foot outside (10 m above its deploy height, ground nearby "
      "at its own height) is NOT taken back", slope(710.0) is None, slope(710.0))
sa = SA()
sa.tac.ground = 705.0
check("D2 on the wall top outside (5 m above the ground nearby, near the wall line) it IS taken back",
      replay([(1, 40.0, -464.0, 710.0), (2, 40.0, -464.0, 710.0)], sa=sa, k=28116) == 2)
sa = SA()
sa.tac.ground = None
check("D3 no ground sample: the rise against the job's own memory decides (711.7 then 719.7: taken back)",
      replay([(1, 70.0, -464.0, 711.7), (2, 40.0, -464.0, 719.7), (3, 40.0, -464.0, 719.7)], sa=sa, k=28116) == 3)

# ---------------------------------------------------------------- C. the hook in twai_siege._update_job
tac = Tac()
sa2 = SG.SiegeAttack(tac)
sa2.phase = "assault"
sa2.jobs = {"A1.2": {"what": "wall piece", "k": 28077, "pos": (25.0, -504.0), "since": 100, "start_d": 250.0, "game": 108}}
for t, x, z, a in H_A12[3:5] + H_A12[5:6]:
    u = {"id": "A1.2", "x": x, "z": z, "alt": a, "width": 7.0}
    tac.siege_motion.update({"tick": t, "units": [u]})
    sa2._update_job({"A1.2": u}, "A1.2", sa2.jobs["A1.2"], tac, t, {"tick": t}) if "A1.2" in sa2.jobs else None
check("C1 _update_job: the climbed game AI unit leaves its job (is on the wall, no_equip), as every climbed unit",
      "A1.2" not in sa2.jobs and "A1.2" in sa2.no_equip, (sa2.jobs, sa2.no_equip))
check("C2 ... TWAI's own log lines: 'is on the wall' and the LG2 line",
      any("A1.2 is on the wall" in s for s in tac.logs) and any(s.startswith("LG2: A1.2 climbed") for s in tac.logs), tac.logs)
tac = Tac()
sa3 = SG.SiegeAttack(tac)
sa3.phase = "assault"
sa3.jobs = {"A1.6": {"what": "wall piece", "k": 28116, "pos": (32.0, -464.0), "since": 100, "start_d": 250.0, "game": 108}}
for t, x, z, a in H_A16:
    u = {"id": "A1.6", "x": x, "z": z, "alt": a, "width": 7.0}
    tac.siege_motion.update({"tick": t, "units": [u]})
    sa3._update_job({"A1.6": u}, "A1.6", sa3.jobs["A1.6"], tac, t, {"tick": t})
check("C3 _update_job: A1.6 at the wall foot stays with the game AI (LG1 keep)", "A1.6" in sa3.jobs and "A1.6" not in sa3.no_equip)

if fails:
    print("RESULT lg2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT lg2: OK (0 errors)")
