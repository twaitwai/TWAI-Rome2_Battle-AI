"""test_twai_in2.py - IN2: the installer installs Claude Code and walks through the login (twai_mod\\start\\
twai_install_claude.py). Fake claude, fake PowerShell, fake answers: nothing is installed and nothing is asked.
Start: python twai_dev\\tests\\test_twai_in2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(_twaipath.TESTS)), "twai_mod", "start"))
import twai_install as TI   # noqa: E402
import twai_install_claude as CL   # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class R:
    def __init__(self, code=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


class Fake:
    """claude and PowerShell. status: list of auth status results in order ('in', 'out', 'old'); answer: test reply."""

    def __init__(self, found=("claude.exe",), status=("in",), answer="ok", install_ok=True):
        self.found, self.status, self.answer, self.install_ok = list(found), list(status), answer, install_ok
        self.runs, self.calls, self.asked, self.said = [], [], [], []

    def find(self):
        return self.found.pop(0) if len(self.found) > 1 else self.found[0]

    def run(self, args, **kw):
        self.runs.append(args)
        if args[1:] == ["--version"]:
            return R(0, "2.1.300 (Claude Code)")
        if args[1:] == ["auth", "status"]:
            s = self.status.pop(0) if len(self.status) > 1 else self.status[0]
            if s == "old":
                return R(2, "", "error: unknown command 'auth'")
            return R(0 if s == "in" else 1, json.dumps({"authMethod": "claude.ai" if s == "in" else "none"}))
        if args[1] == "-p":
            if self.answer is None:
                return R(1, "not json")
            return R(0, json.dumps({"is_error": self.answer != "ok", "result": self.answer}))
        return R(9)

    def call(self, args):
        self.calls.append(args)
        if args[0] == "powershell" and self.install_ok:
            self.found = ["claude.exe"]
        return 0

    def ask(self, text, reply="y"):
        self.asked.append(text)
        return reply


def walk(fake, reply="y", tty=True):
    res = CL.guide(ask=lambda t: fake.ask(t, reply), tty=tty, find=fake.find, run=fake.run, call=fake.call,
                   say=fake.said.append)
    return res


# status and answer parsing
f = Fake()
check("auth status logged in", CL.auth_status("claude.exe", f.run) == "in")
check("auth status logged out", CL.auth_status("claude.exe", Fake(status=("out",)).run) == "out")
check("old version without 'claude auth' is unknown", CL.auth_status("claude.exe", Fake(status=("old",)).run) == "unknown")
check("auth status that does not start is unknown",
      CL.auth_status("claude.exe", lambda *a, **k: (_ for _ in ()).throw(OSError("x"))) == "unknown")
check("answer test ok", CL.answer_test("claude.exe", f.run)[0] is True)
check("answer test error reply fails", CL.answer_test("claude.exe", Fake(answer="Credit balance too low").run)[0] is False)
check("answer test without json fails", CL.answer_test("claude.exe", Fake(answer=None).run)[0] is False)

# present and logged in: nothing to do, no test question
f = Fake()
check("present and logged in is ready", walk(f) == "ready", f.said)
check("... without a question and without a test", not f.asked and not any(a[1] == "-p" for a in f.runs), f.runs)

# missing: asks first, installs only on a yes
f = Fake(found=(None,))
check("missing and no is skipped", walk(f, reply="n") == "skipped" and not f.calls, f.calls)
f = Fake(found=(None,), status=("out", "in"))
res = walk(f)
check("missing, yes: installs with the official PowerShell command",
      f.calls and f.calls[0][0] == "powershell" and f.calls[0][-1] == CL.INSTALL_PS, f.calls)
check("... then logs in with 'claude auth login'", ["claude.exe", "auth", "login"] in f.calls, f.calls)
check("... then the test question and ready", res == "ready" and any(a[1] == "-p" for a in f.runs), (res, f.said))
check("... asked twice (install, login)", len(f.asked) == 2, f.asked)
f = Fake(found=(None,), install_ok=False)
check("install without claude afterwards is not installed", walk(f) == "not installed"
      and any(CL.INSTALL_PS in s for s in f.said), f.said)

# login
f = Fake(status=("out",))
check("login declined is not logged in", walk(f, reply="n") == "not logged in" and not f.calls, f.calls)
f = Fake(status=("out", "out"))
check("login failed is not logged in", walk(f) == "not logged in", f.said)
f = Fake(status=("out", "in"), answer="Your plan has no Claude Code")
check("logged in but no answer names the plan", walk(f) == "no answer" and any("free plan" in s for s in f.said), f.said)
f = Fake(status=("old",), answer="Not logged in")
res = walk(f)
check("old version: plain claude with /exit for the login", ["claude.exe"] in f.calls and res == "no answer"
      and any("/exit" in s for s in f.said), (f.calls, res, f.said))
f = Fake(status=("old",))
check("old version that answers is ready without a login", walk(f) == "ready" and not f.calls, f.calls)

# not interactive: never asks, never installs
f = Fake(found=(None,))
check("no window: missing is skipped without asking", walk(f, tty=False) == "skipped" and not f.asked and not f.calls)
f = Fake(status=("out",))
check("no window: not logged in without asking", walk(f, tty=False) == "not logged in" and not f.asked)

# hook in the installer
src = inspect.getsource(TI._run)
check("installer calls the walk behind IN2_ON and --no-claude",
      "if CL.IN2_ON and \"--no-claude\" not in argv:" in src and "CL.guide(" in src)
check("installer list finds claude like TWAI does", "CL.find_claude()" in src)
check("switch on by default", CL.IN2_ON is True)

print("RESULT in2: OK (0 errors)" if not fails else "RESULT in2: %d FAILED: %s" % (len(fails), ", ".join(fails)))
sys.exit(len(fails))
