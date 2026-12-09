"""test_twai_inst1.py - INST1: Claude check without a prompt, level 1 without Claude, the game folder from the registry,
config.json fix, the runtime fallback to the tactician alone (twai_mod\\start\\twai_inst1.py). The claude command is
mocked: no real Claude call, no registry read, no file outside a temp folder.
Start: python twai_dev\\tests\\test_twai_inst1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import types

ROOT = os.path.dirname(os.path.dirname(_twaipath.TESTS))
START = os.path.join(ROOT, "twai_mod", "start")
sys.path.insert(0, START)
import twai_inst1 as I1      # noqa: E402
import twai_install as TI    # noqa: E402
import twai_general2 as G2   # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class FakeRun:
    """Stands in for subprocess.run: answers --version and auth status, records every call."""

    def __init__(self, version_rc=0, auth_rc=0, auth_out='{"loggedIn": true, "authMethod": "claude.ai"}'):
        self.calls, self.version_rc, self.auth_rc, self.auth_out = [], version_rc, auth_rc, auth_out

    def __call__(self, args, **_kw):
        self.calls.append(list(args))
        if "--version" in args:
            return types.SimpleNamespace(returncode=self.version_rc, stdout="2.1.0 (Claude Code)", stderr="")
        if "auth" in args:
            return types.SimpleNamespace(returncode=self.auth_rc, stdout=self.auth_out, stderr="")
        raise AssertionError("unexpected claude call: %s" % args)


EXE = "C:\\fake\\claude.exe"

# 1. Claude check
check("no claude.exe: missing", I1.claude_state(find=lambda: None) == ("missing", None))
r = FakeRun(version_rc=1)
check("claude.exe that does not start: missing", I1.claude_state(find=lambda: EXE, run=r)[0] == "missing")
r = FakeRun()
check("logged in: in", I1.claude_state(find=lambda: EXE, run=r) == ("in", EXE))
check("the check sends no prompt (no -p, only --version and auth status)",
      r.calls and all("-p" not in c for c in r.calls) and len(r.calls) == 2, r.calls)
check("not logged in (auth status exit 1): out",
      I1.claude_state(find=lambda: EXE, run=FakeRun(auth_rc=1, auth_out='{"loggedIn": false}'))[0] == "out")
check("old version without claude auth: unknown",
      I1.claude_state(find=lambda: EXE, run=FakeRun(auth_rc=2, auth_out="error: unknown command"))[0] == "unknown")

# 2. level choice
check("missing: level 1 whatever was typed", I1.level_for("3", "missing") == ("easy", "rules"))
check("not logged in: level 1 with the rules backend", I1.level_for("2", "out") == ("easy", "rules"))
check("ready: 1 easy without Claude, 2 normal, Enter keeps the old default hard",
      [I1.level_for(c, "in") for c in ("1", "2", "")] == [("easy", "rules"), ("normal", "claude"), ("hard", "claude")])
check("unknown login counts as ready", I1.level_for("2", "unknown") == ("normal", "claude"))


def never(_p):
    raise AssertionError("asked without Claude")


said = []
check("missing: no menu, no question, level 1", I1.choose("missing", ask=never, say=said.append) == ("easy", "rules"))
txt = "\n".join(said)
check("missing: message in English only names the installer",   # owner 09.12.: English only
      "DE:" not in txt and "Stufe" not in txt and "1 Install TWAI.bat" in txt and "level 1" in txt, txt)
asked = []
check("ready: one question, the answer is taken",
      I1.choose("in", ask=lambda p: asked.append(p) or "2", say=lambda _s: None) == ("normal", "claude") and len(asked) == 1)


def eof(_p):
    raise EOFError


check("ready: no input (EOF) gives the default", I1.choose("in", ask=eof, say=lambda _s: None) == ("hard", "claude"))
I1.INST1_ON = False
check("switch off: old behaviour, the typed level stays", I1.level_for("2", "out") == ("normal", "claude"))
I1.INST1_ON = True

# 3. game folder and config.json
reg = {("HKEY_CURRENT_USER", "SteamPath"): "d:/games/steam", ("HKEY_LOCAL_MACHINE", "InstallPath"): "D:\\Games\\Steam"}
steams = I1.registry_steam(read=lambda hive, _key, name: reg.get((hive, name)))
check("registry: Steam folder with slashes turned, the same folder once", steams == [os.path.normpath("d:\\games\\steam")],
      steams)
g = I1.find_game(game_dir=lambda: None, steams=["X:\\a", "X:\\b"],
                 find=lambda s: s + "\\steamapps\\common\\Total War Rome II" if s.endswith("b") else None)
check("game folder from the second registry Steam folder", g == "X:\\b\\steamapps\\common\\Total War Rome II", g)
with tempfile.TemporaryDirectory() as tmp:
    game = os.path.join(tmp, "Rome2")
    os.makedirs(os.path.join(game, "data"))
    open(os.path.join(game, "data", "data.pack"), "w").close()   # PACK2 fix 09.12.: a game folder holds data.pack
    cfg = os.path.join(tmp, "config.json")
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"game_dir": os.path.join(tmp, "nowhere"), "other": 1}, f)
    res = I1.fix_config(game, path=cfg)
    with open(cfg, encoding="utf-8") as f:
        c = json.load(f)
    check("wrong game_dir in config.json: written, other keys kept",
          res == "written" and c["game_dir"] == game and c.get("other") == 1, (res, c))
    check("right game_dir stays as it is", I1.fix_config(game, path=cfg) == "kept")
    check("no game found: config.json untouched", I1.fix_config(None, path=cfg) == "skipped")

# 4. command line: only the state word on stdout
I1.claude_state, real = (lambda **_k: ("out", EXE)), I1.claude_state
out, err = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    I1.main(["level"])
I1.claude_state = real
check("level command: stdout 'easy rules', the message on stderr",
      out.getvalue().strip() == "easy rules" and "claude auth login" in err.getvalue(), (out.getvalue(), err.getvalue()))

# 5. installer: Claude is optional
rows = {item: (ok, req) for item, ok, req, _h in TI.checks(None, which=lambda _n: None, reqs=[], karten="")}
check("installer: missing Claude Code is not a required part", rows["Claude Code (levels 2 and 3 only)"] == (False, False))

# 6. level 1 never calls claude, a failing Claude falls back to the tactician alone
nb = G2.NoBackend()
check("level 1 backend: no claude program, no system prompt (no --help probe), ask answers without Claude",
      not hasattr(nb, "exe") and not hasattr(nb, "system_prompt") and nb.ask("x") == (None, "without Claude"))
errors = []
cmd = types.SimpleNamespace(fails=0, plans=0, no_claude=False, pending=None, log=lambda _s: None,
                            diag=types.SimpleNamespace(error=lambda code, _t: errors.append(code)),
                            tac=types.SimpleNamespace(last_ask=5))
for _ in range(G2.MAX_FAILS):
    th = threading.Thread(target=lambda: None)
    th.start()
    th.join()
    cmd.pending = (th, {"t0": 0.0, "t1": 1.0, "plan": None, "err": "Invalid API key", "tick": 30,
                        "why": ["Battle start"]})
    G2.Commander.collect(cmd, {"tick": 30})
check("Claude fails twice: the tactician leads alone (no_claude, E107), the start plan was asked again",
      cmd.no_claude and errors == ["E107"] and cmd.tac.last_ask is None, (cmd.no_claude, errors))
ps = open(os.path.join(START, "twai_start3.ps1"), encoding="utf-8").read()
check("start script: level from twai_inst1, test question only with Claude, level 1 pre-check without Claude lines",
      "$inst1 level" in ps and 'if ($backend -eq "claude") { & $py @pyPre "$code\\twai_diag.py" check --dir "$game" --online }'
      in ps and "--no-claude }" in ps)

print("\nRESULT inst1: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
sys.exit(len(fails))
