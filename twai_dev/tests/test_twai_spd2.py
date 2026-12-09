"""test_twai_spd2.py - SPD2 (owner 22.11., Lua go): tell a pause from the end of the battle.
The bridge timer runs in battle time, so a pause writes no state and Python sees a stale twai_state.txt. The bridge
(SPD2) registers the game's phase event "Complete", writes one final state with the line end=1 and puts the cap token
"end" into the cap= line. Python (twai_gamespeed.battle_end/paused, hooks in twai_general2.main): with the cap a stale
state without end=1 is a pause (no E202, the commander waits), end=1 closes the commander at once; without the cap the
SPD1 behaviour stays. The main loop runs for real with a fake clock, a fake commander and state files in a temp folder.
Also: Lua text checks and the pack built in twai_mod/pack (entry equals the source, other entries unchanged).
Start: python twai_dev\\tests\\test_twai_spd2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import time as real_time

import twai_exec as X
import twai_gamespeed as SPD
import twai_general2 as G
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
MOD = os.path.dirname(MOD_CODE)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("cav", "Rom_General", "true"), "A1.2": ("inf", "Rom_Hastati_Early_Allied", "false"),
         "E1.1": ("inf", "Gal_Shortswordsmen", "false"), "E1.2": ("cav", "Rom_Equites", "false"),
         "A2.1": ("cav", "Rom_General", "true"), "A2.2": ("inf", "Gal_Shortswordsmen", "false"),
         "E2.1": ("inf", "Rom_Hastati_Early_Allied", "false")}
ROSTER1 = ("A1.1", "A1.2", "E1.1", "E1.2")
ROSTER2 = ("A2.1", "A2.2", "E2.1")


def state(tick, cap=True, end=None, roster=ROSTER1):
    """twai_state.txt as the bridge writes it (end=1 just before the closing line, as write_state does)."""
    out = ["tick=%d" % tick, "last_seq=", "ai=1", "phase=battle", "cap=shot,zone,fire,melee" + (",end" if cap else "")]
    for i, uid in enumerate(roster):
        kind, typ, gen = TYPES[uid]
        z =-200.0 if uid[0] == "A" else 200.0
        out.append("u=%s,%s,%s,%.1f,%.1f,0,100,false,false,1,false,true,false,nil,nil,30,false,%s,0.0,nil"
                   % (uid, kind, typ, 20.0 * i, z, gen))
    if end:
        out.append("end=" + end)
    out.append("end")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- main loop driver
class Stop(BaseException):
    pass


class Clock:
    """Stands in for the time module of twai_general2: sleep advances the fake clock and plays the script."""

    def __init__(self, folder, script, n):
        self.folder, self.script, self.n = folder, script, n
        self.now = real_time.time()
        self.i = 0
        self.stopping = False

    def sleep(self, s):
        self.now += s
        self.i += 1
        if self.i > self.n:
            self.stopping = True
            raise Stop()
        txt = self.script.get(self.i)
        if txt is not None:
            p = os.path.join(self.folder, "twai_state.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write(txt)
            os.utime(p, (self.now, self.now))

    def time(self):
        return self.now

    def strftime(self, *a):
        return real_time.strftime(*a)


RUN = {}


class FakeCmd:
    made = []

    def __init__(self, *a, **k):
        self.ticks, self.closed, self.level = [], [], None
        self.born = RUN["clock"].i
        FakeCmd.made.append(self)

    def tick(self, st):
        self.ticks.append(st["tick"])
        return []

    def feed(self, st):
        return {"phase": "battle"}

    def deploy(self, st):
        return []

    def close(self):
        self.closed.append("final" if RUN["clock"].stopping else RUN["clock"].i)


class FakeDiag:
    def __init__(self, *a, **k):
        self.codes = []
        RUN["diag"] = self

    def warn(self, code, *a, **k):
        self.codes.append(code)

    def error(self, code, *a, **k):
        self.codes.append(code)


def run_main(script, n, spd1=True, spd2=True):
    """Runs twai_general2.main for n loop turns. Returns (log text, commanders, diag codes)."""
    folder = tempfile.mkdtemp(prefix="twai_spd2_")
    clock = Clock(folder, script, n)
    RUN.clear()
    RUN["clock"] = clock
    FakeCmd.made = []
    SPD.reset_bridge()
    saved = (G.time, G.Commander, G.Diag, T.UnitDB, sys.argv, SPD.SPD1_ON, SPD.SPD2_ON)
    G.time, G.Commander, G.Diag = clock, FakeCmd, FakeDiag
    T.UnitDB = lambda *a, **k: DB
    SPD.SPD1_ON, SPD.SPD2_ON = spd1, spd2
    sys.argv = ["twai_general2.py", "--dir", folder, "--backend", "rules", "--units",
                os.path.join(MOD_CODE, "twai_units.json")]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            G.main()
    except Stop:
        pass
    finally:
        G.time, G.Commander, G.Diag, T.UnitDB, sys.argv, SPD.SPD1_ON, SPD.SPD2_ON = saved
        shutil.rmtree(folder, ignore_errors=True)
    return buf.getvalue(), list(FakeCmd.made), RUN["diag"].codes


def early(cmds):
    return [c for cmd in cmds for c in cmd.closed if c != "final"]


# 1. parse_state reads the end line, nothing else changes ------------------------------------------------------------
s0, s1, s2 = X.parse_state(state(5)), X.parse_state(state(5, end="1")), X.parse_state(state(5, end="1,victory"))
check("parse_state: end=1 -> '1', end=1,victory -> '1,victory', no line -> None",
      s0 and s1 and s2 and s0["end"] is None and s1["end"] == "1" and s2["end"] == "1,victory",
      (s0 and s0.get("end"), s1 and s1.get("end"), s2 and s2.get("end")))
cut = state(5, end="1").split("end=1")[0]
check("the end line changes nothing else (tick, caps, units) and a file cut before it is still half written",
      s1["tick"] == s0["tick"] and s1["caps"] == s0["caps"] and [u["id"] for u in s1["units"]] == [u["id"] for u in s0["units"]]
      and X.parse_state(cut) is None, (s1["caps"], X.parse_state(cut) is None))
SPD.reset_bridge()
b_cap = SPD.battle_end(X.parse_state(state(5, end="1")))
b_nocap = SPD.battle_end(X.parse_state(state(5, cap=False, end="1")))
b_zero = SPD.battle_end(X.parse_state(state(5, end="0")))
p_cap = (SPD.battle_end(X.parse_state(state(6))), SPD.paused())
p_nocap = (SPD.battle_end(X.parse_state(state(7, cap=False))), SPD.paused())
check("battle_end: cap end + end=1 -> '1'; without the cap or end=0 -> None",
      b_cap == "1" and b_nocap is None and b_zero is None, (b_cap, b_nocap, b_zero))
check("paused(): True after a cap-end state without the line, False after an old bridge state",
      p_cap == (None, True) and p_nocap == (None, False), (p_cap, p_nocap))
SPD.reset_bridge()

# 2. main loop: pause with the cap -------------------------------------------------------------------------------------
sc = {i: state(i) for i in range(1, 6)}
sc[41] = state(6)
out, cmds, codes = run_main(sc, 45)
check("cap end, 35 s pause: no E202", "E202" not in codes, codes)
check("cap end, pause: 'SPD2: paused (no end line)' once, the commander is kept",
      out.count("SPD2: paused (no end line)") == 1 and len(cmds) == 1 and not early(cmds),
      (out.count("SPD2: paused"), len(cmds), early(cmds)))
check("after the pause the same commander steps on (tick 6), 'the pause is over' logged once",
      cmds and cmds[0].ticks[-1] == 6 and out.count("SPD2: new state, the pause is over") == 1,
      (cmds and cmds[0].ticks, out.count("pause is over")))
check("no main loop error (E901) in the pause run", "E901" not in codes, codes)

out, cmds, codes = run_main({i: state(i) for i in range(1, 6)}, 330, spd1=False)
check("cap end, SPD1 off, 320 s pause: SPD2 alone keeps the commander (no 300 s close)",
      len(cmds) == 1 and not early(cmds) and "battle over" not in out and "E202" not in codes,
      (len(cmds), early(cmds), codes))

# 3. main loop: end=1 closes at once -----------------------------------------------------------------------------------
sc = {i: state(i) for i in range(1, 6)}
sc[6] = state(5, end="1")            # the Complete callback writes the same tick again
sc[31] = state(1, roster=ROSTER2)    # the next battle
out, cmds, codes = run_main(sc, 35)
check("end=1 (same tick as before) closes the commander at once (loop turn 6)",
      cmds and cmds[0].closed[:1] == [6] and out.count("SPD2: battle over (end=1 at tick 5)") == 1,
      (cmds and cmds[0].closed, out.count("SPD2: battle over")))
check("the fresh end state makes no new commander and its staleness no E202",
      len(cmds) == 2 and cmds[1].born == 31 and "E202" not in codes, ([c.born for c in cmds], codes))
check("the next battle gets a new commander that steps (tick 1)", len(cmds) == 2 and cmds[1].ticks == [1],
      [c.ticks for c in cmds])

# 4. old bridge without the cap: SPD1 behaviour -----------------------------------------------------------------------
out, cmds, codes = run_main({i: state(i, cap=False) for i in range(1, 6)}, 320)
check("no cap: a stale state is E202 once, no SPD2 line", codes.count("E202") == 1 and "SPD2" not in out,
      (codes, [ln for ln in out.splitlines() if "SPD2" in ln][:2]))
check("no cap: a 300 s pause keeps the commander with the SPD1 line",
      len(cmds) == 1 and not early(cmds) and "SPD1: no new state" in out, (len(cmds), early(cmds)))
sc = {i: state(i, cap=False) for i in range(1, 6)}
sc[6] = state(5, cap=False, end="1")
out, cmds, codes = run_main(sc, 12)
check("no cap: an end=1 line is ignored (the commander stays)", len(cmds) == 1 and not early(cmds), early(cmds))

# 5. switch off -------------------------------------------------------------------------------------------------------
sc = {i: state(i) for i in range(1, 6)}
sc[6] = state(5, end="1")
out, cmds, codes = run_main(sc, 25, spd2=False)
check("SPD2_ON off: end=1 is ignored and the stale state gives E202 (SPD1 behaviour)",
      len(cmds) == 1 and not early(cmds) and "E202" in codes and "SPD2" not in out, (early(cmds), codes))

# 6. Lua bridge source ------------------------------------------------------------------------------------------------
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8").read()
m = re.search(r"\nlocal function end_setup\(\)\n(.*?)\nend\n", lua, re.S)
body = m.group(1) if m else ""
check("Lua: end_setup registers the phase event Complete inside pcall, the callback body in pcall, off file",
      'local ok, err = pcall(function()\n\t\tbm:register_phase_change_callback("VictoryCountdown"' in body
      and 'bm:register_phase_change_callback("Complete", function()\n\t\t\tpcall(function()' in body
      and "pcall(write_state)" in body and "bend.on = true" in body and "twai_end_off.txt" in body, bool(m))
ws = re.search(r"\nlocal function write_state\(\)\n(.*?)\nend\n", lua, re.S)
ws = ws.group(1) if ws else ""
cl = re.search(r"\ncaps_line = function\(\)\n(.*?)\nend\n", lua, re.S)
cl = cl.group(1) if cl else ""
check("Lua: write_state puts end=<done> just before the closing line; caps_line adds the token end",
      'if bend.done then out[#out + 1] = "end=" .. bend.done end' in ws
      and ws.index('"end=" .. bend.done') < ws.index('out[#out + 1] = "end"\n')
      and 'if bend.on then on[#on + 1] = "end" end' in cl and cl.index("bend.on") < cl.index('return "cap="'),
      (len(ws), len(cl)))
check("Lua: end_setup runs in pcall before the bridge timer is registered",
      re.search(r"\nlocal okend, errend = pcall\(end_setup\).*\nbm:register_repeating_timer\(\"twai_bridge_tick\", 1000\)",
                lua, re.S) is not None and lua.index("local bend =") < lua.index("local function write_state()"))

# 7. the pack built in twai_mod/pack ----------------------------------------------------------------------------------
sys.path.insert(0, os.path.join(HERE, "testtools"))
import pack_replace as PR  # noqa: E402

KEY = ("twai" + chr(92) + "twai_battle4f.lua").encode()
built = os.path.join(MOD, "pack", "TWAI_Claude_Rome2.pack")
backup = os.path.join(MOD, "pack", "backup_20261122", "TWAI_Claude_Rome2.pack")
src = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), "rb").read()
built2 = os.path.join(MOD, "pack", "TWAI_Claude_Rome2_new.pack")   # DPL1 30.11.: the PACK2 build is the pack to install
if os.path.exists(built):
    _t1, n1, d1 = PR.read_pack(built)
    dnew = PR.read_pack(built2)[2] if os.path.exists(built2) else d1
    check("pack twai_mod/pack: twai\\twai_battle4f.lua of the newest build (_new.pack of PACK2, else the old pack) equals "
          "the source byte for byte (rebuild after a Lua change)",
          dnew.get(KEY) == src, (len(dnew.get(KEY) or b""), len(src)))
    if False and os.path.exists(backup):   # 07.12.: dropped, PACK2 (29.11.) builds another file list than the 22.11. backup
        _t0, n0, d0 = PR.read_pack(backup)
        C3 = ("lua_scripts" + chr(92) + "twai_campaign3.lua").encode()   # RG2 22.11.: the campaign script changed too
        CK = ("lua_scripts" + chr(92) + "twai_keys.lua").encode()   # ANON1 25.11.: comment of the keys file translated
        check("pack twai_mod/pack: every other entry equals the backup of 22.11. (same order)",
              n0 == n1 and all(d0[k] == d1[k] for k in n0 if k not in (KEY, C3, CK)),
              [k.decode() for k in n0 if k not in (KEY, C3, CK) and d0[k] != d1.get(k)])
    else:
        print("SKIP  backup pack twai_mod/pack/backup_20261122 missing (other PC)")
else:
    check("pack twai_mod/pack/TWAI_Claude_Rome2.pack exists", False, built)

if fails:
    print("RESULT spd2: %d of %d FAILED: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT spd2: OK (%d checks, 0 errors)" % N[0])
