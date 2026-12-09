"""test_twai_inst3.py - INST3: installer progress bar (twai_install_bar.py, wired into twai_install.py).
Start: python twai_dev\tests\test_twai_inst3.py"""
import _twaipath  # noqa: F401,E402
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(_twaipath.TESTS)), "twai_mod", "start"))
import twai_install as TI
import twai_install_bar as BR

fails = []


def check(name, ok, info=""):
    print("PASS" if ok else "FAIL", name, "" if ok else info)
    if not ok:
        fails.append(name)


class Out(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


check("weights sum to 100", BR.total_weight() == 100, BR.total_weight())
check("9 steps, order python pip game pack maps units claude icons checks",
      [s[0] for s in BR.STEPS] == ["python", "pip", "game", "pack", "maps", "units", "claude", "icons", "checks"])
check("pip and units are the heavy steps", sorted(BR.STEPS, key=lambda s: -s[1])[0][0] == "units"
      and {s[0] for s in sorted(BR.STEPS, key=lambda s: -s[1])[:3]} == {"units", "maps", "pip"})
check("every step has English and German text", all(s[2] and s[3] for s in BR.STEPS))
check("bar at 0 percent", BR.bar_text(0) == "[" + "." * 20 + "] 0%", BR.bar_text(0))
check("bar at 50 percent", BR.bar_text(50) == "[" + "#" * 10 + "." * 10 + "] 50%", BR.bar_text(50))
check("bar at 100 percent", BR.bar_text(100) == "[" + "#" * 20 + "] 100%", BR.bar_text(100))
check("bar clamps", BR.bar_text(150).endswith("100%") and BR.bar_text(-5).endswith("0%"))
ln = BR.line_text(35, 4, 9, "A")
check("line format", ln == "[#######.............] 35%  Step 4 of 9: A", ln)
check("German line", BR.line_text(35, 4, 9, "A", lg="de").startswith("[#######.............] 35%  Schritt 4 von 9"))

# plain output: one line per step, no carriage return
o = Out(False)
p = BR.Progress(out=o, lg="en")
for i in range(1, 10):
    p.start(i)
    p.finish()
p.done()
txt = o.getvalue()
check("plain mode: no carriage return", "\r" not in txt)
check("plain mode: one line per step plus the end line", len(txt.splitlines()) == 10, len(txt.splitlines()))
check("plain mode: ends with 100% Done", txt.splitlines()[-1].startswith("[" + "#" * 20 + "] 100%")
      and "Done" in txt.splitlines()[-1])
check("plain mode: step 2 shows the weight of step 1 (2%)", "] 2%  Step 2 of 9" in txt)

# live mode: in place with \r, a question is not overwritten
o = Out(True)
p = BR.Progress(out=o, spin_delay=0.05, lg="en", cols=79)
p.start(7)
ans = p.ask("Install? [y/n] ", reader=lambda t: o.write(t) and "y")
t = o.getvalue()
k = t.index("Install?")
check("question: bar line ended with a newline before it", t[:k].endswith("\n"), repr(t[max(0, k - 5):k]))
check("question: answer returned", ans == "y")
check("live mode: redraw with carriage return", "\r" in t)
p.say("hello")
check("say: text on its own line", "\nhello\n" in o.getvalue())
p.done()
check("live mode: ends with done line", o.getvalue().rstrip().endswith("Done"))

# spinner shows seconds on a long step
import time
o = Out(True)
p = BR.Progress(out=o, spin_delay=0.05, lg="en", cols=79)
p.start(6, animate=True)
time.sleep(0.3)
p.finish()
check("long step: spinner and seconds on the line", any(c in o.getvalue() for c in "|/-\\") and "s" in o.getvalue()
      and "0s" in o.getvalue())
check("spinner thread stopped", p._thread is None)

# fits the console: no drawn chunk longer than width-1, steps in one line
for w in (80, 120):
    o = Out(True)
    p = BR.Progress(out=o, spin_delay=0.01, lg="de", cols=w - 1)
    for i in range(1, 10):
        p.start(i, animate=(i in (2, 5, 6)))
        time.sleep(0.03)
        p.finish()
    p.done()
    chunks = [c for c in o.getvalue().replace("\n", "\r").split("\r") if c]
    check("width %d: no chunk longer than width-1" % w, max(len(c) for c in chunks) <= w - 1, max(len(c) for c in chunks))
    check("width %d: bar and percent kept" % w, all(c.startswith("[") and "%" in c[:30] for c in chunks))
    check("width %d: 9 steps give exactly 1 newline (at done)" % w, o.getvalue().count("\n") == 1, o.getvalue().count("\n"))
o = Out(True)
p = BR.Progress(out=o, lg="en", cols=79)
p.start(5)
p.info("Reading the zebra data ...")
check("info in live mode: no newline, nothing printed", "\n" not in o.getvalue() and "zebra" not in o.getvalue())
p.say("warning")
check("warning in live mode: own line", "\nwarning\n" in o.getvalue())
p.done()
o = Out(False)
p = BR.Progress(out=o, lg="en")
p.info("hello")
check("info without a console is printed", "hello" in o.getvalue())
check("TWAI_LANG=de picks German", BR.lang(env={"TWAI_LANG": "de"}) == "de")
check("TWAI_LANG=en beats a German Windows", BR.lang(env={"TWAI_LANG": "en"}, ui=0x0407) == "en")
check("German Windows UI no longer picks German (owner 09.12.: English only)", BR.lang(env={}, ui=0x0407) == "en" and BR.lang(env={}, ui=0x0409) == "en")

# off switch
check("TWAI_NO_BAR=1 turns it off", BR.bar_enabled(env={"TWAI_NO_BAR": "1"}) is False)
check("--no-bar turns it off", BR.bar_enabled(env={}, argv=["--no-bar"]) is False)
check("default is on", BR.bar_enabled(env={}) is True)
check("disabled Progress prints nothing", (lambda: (lambda o, p: (p.start(1), p.finish(), p.done(), o.getvalue())[-1])(
    *(lambda o: (o, BR.Progress(out=o, enabled=False)))(Out(True))))() == "")

# installer wiring: main with everything skipped, bar off and on
import contextlib
args = ["--no-pip", "--no-pack", "--no-maps", "--no-units", "--no-claude", "--no-logo"]
buf = io.StringIO()
os.environ["TWAI_NO_BAR"] = "1"
with contextlib.redirect_stdout(buf):
    TI.main(args)
check("installer with the bar off prints no bar", "Step 1 of 9" not in buf.getvalue())
del os.environ["TWAI_NO_BAR"]
os.environ["TWAI_LANG"] = "en"
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    TI.main(args)
out = buf.getvalue()
check("installer prints all 9 steps in order", all(("Step %d of 9" % i) in out for i in range(1, 10))
      and out.index("Step 1 of 9") < out.index("Step 9 of 9"))
check("installer ends the bar at 100 percent before the summary", out.index("100%") < out.index("(need"))
check("BAR is reset after main", TI.BAR is None)

print("RESULT:", "OK" if not fails else "FAILED (%d)" % len(fails))
sys.exit(len(fails))
