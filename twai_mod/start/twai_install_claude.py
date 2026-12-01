"""twai_install_claude.py - IN2 (owner 20.11.2026): the installer also installs Claude Code and walks through the login.

Claude Code is only needed for levels 2 and 3 (common.7: TWAI plays level 1 without it). It needs a paid Claude plan
(Pro, Max or higher); the free plan has no Claude Code. Steps, each only after a yes in the window:
1. Claude Code missing: install it with the official command (docs code.claude.com/docs/en/setup, 20.11.):
   PowerShell  irm https://claude.ai/install.ps1 | iex   (claude.exe lands in %USERPROFILE%\\.local\\bin, no admin)
2. Not logged in ("claude auth status" exit 1): "claude auth login" opens the browser for the Claude account.
   Older versions without "claude auth": plain "claude", log in, then type /exit.
3. After an install or a login: one short test question (the same as twai_diag: haiku, no tools) shows that the
   subscription answers.
Never asks and never installs when the window is not interactive. Switch IN2_ON.
"""
import json
import os
import shutil
import subprocess
import sys

IN2_ON = True
INSTALL_PS = "irm https://claude.ai/install.ps1 | iex"
INSTALL_CMD = "curl -fsSL https://claude.ai/install.cmd -o install.cmd && install.cmd && del install.cmd"
DOCS = "https://code.claude.com/docs/en/setup"
TEST_ARGS = ["-p", "Answer only with ok", "--output-format", "json", "--tools", "", "--strict-mcp-config",
             "--no-session-persistence", "--model", "haiku"]

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(os.path.dirname(HERE), "code")


def find_claude():
    """claude.exe from the PATH or the usual install folders (twai_diag.find_claude, the same search TWAI uses)."""
    try:
        if CODE not in sys.path:
            sys.path.insert(0, CODE)
        import twai_diag
        return twai_diag.find_claude()
    except Exception:   # noqa: BLE001 (fall back to the PATH and the native install folder)
        exe = shutil.which("claude")
        home_exe = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe")
        return exe or (home_exe if os.path.isfile(home_exe) else None)


def version(exe, run=subprocess.run):
    try:
        r = run([exe, "--version"], capture_output=True, text=True, timeout=60)
        return (r.stdout or r.stderr or "").strip()[:60] if r.returncode == 0 else None
    except Exception:   # noqa: BLE001
        return None


def auth_status(exe, run=subprocess.run):
    """'in', 'out' or 'unknown' (old version without "claude auth", or it did not start)."""
    try:
        r = run([exe, "auth", "status"], capture_output=True, text=True, timeout=60)
    except Exception:   # noqa: BLE001
        return "unknown"
    if r.returncode not in (0, 1):
        return "unknown"
    try:
        method = json.loads(r.stdout or "{}").get("authMethod")
    except ValueError:
        return "unknown"
    if r.returncode == 1 or method in (None, "none"):
        return "out"
    return "in"


def answer_test(exe, run=subprocess.run):
    """(ok, detail): one short question, the answer must contain ok."""
    try:
        r = run([exe] + TEST_ARGS, capture_output=True, text=True, timeout=120,
                cwd=os.environ.get("TEMP") or os.path.expanduser("~"))
        out = json.loads(r.stdout)
        res = str(out.get("result", ""))
        return (not out.get("is_error") and "ok" in res.lower()), res[:80]
    except Exception as e:   # noqa: BLE001
        return False, str(e)[:80]


def install(call=subprocess.call, say=print):
    """Runs the official PowerShell install command in this window. Returns its exit code."""
    try:
        return call(["powershell", "-NoProfile", "-Command", INSTALL_PS])
    except Exception as e:   # noqa: BLE001 (no PowerShell)
        say("PowerShell did not start: %s" % e)
        return 1


def login(exe, status, call=subprocess.call, say=print):
    """Starts the login in this window: "claude auth login", or plain "claude" for an old version."""
    if status == "unknown":
        say("Claude Code starts now. Log in in the browser, then type /exit and press Enter to come back here.")
        args = [exe]
    else:
        say("A browser window opens: log in with your Claude account (Pro or Max).")
        say("If no browser opens, press c to copy the link and paste it into the browser.")
        args = [exe, "auth", "login"]
    try:
        return call(args)
    except Exception as e:   # noqa: BLE001
        say("Claude Code did not start: %s" % e)
        return 1


def yes(ask, text):
    try:
        return ask(text + " [y/n] ").strip().lower() in ("y", "yes", "j", "ja")
    except (EOFError, KeyboardInterrupt):
        return False


def guide(ask=input, tty=None, find=find_claude, run=subprocess.run, call=subprocess.call, say=print):
    """The whole walk. Returns 'ready', 'skipped', 'not installed', 'not logged in' or 'no answer'."""
    tty = sys.stdin.isatty() if tty is None else tty
    exe = find()
    fresh = False
    if not exe:
        if not tty:
            say("Claude Code is missing (levels 2 and 3 only). Start '1 Install TWAI.bat' by double click to install it.")
            return "skipped"
        say("\nClaude Code is missing. TWAI plays level 1 without it; levels 2 and 3 need it and a paid Claude plan "
            "(Pro or Max).")
        if not yes(ask, "Install Claude Code now?"):
            say("Claude Code skipped. Later: run this installer again.")
            return "skipped"
        install(call, say)
        exe = find()
        if not exe:
            say("Claude Code was not found after the install. Open a new PowerShell and type: %s" % INSTALL_PS)
            say("In cmd: %s   Help: %s" % (INSTALL_CMD, DOCS))
            return "not installed"
        say("Claude Code installed: %s (%s)" % (exe, version(exe, run) or "version unknown"))
        fresh = True
    status = auth_status(exe, run)
    if status == "unknown" and not fresh and answer_test(exe, run)[0]:   # old version: the answer shows the login
        say("Claude Code is there and answers: %s" % exe)
        return "ready"
    if status != "in":
        if not tty:
            say("Claude Code is not logged in. Start '1 Install TWAI.bat' by double click, or type: claude auth login")
            return "not logged in"
        if not yes(ask, "Claude Code is not logged in yet. Log in now?"):
            say("Login skipped. Later: run this installer again, or type: claude auth login")
            return "not logged in"
        login(exe, status, call, say)
        status = auth_status(exe, run)
        if status == "out":
            say("Still not logged in. Try again with: claude auth login")
            return "not logged in"
        fresh = True
    if not fresh:
        say("Claude Code is there and logged in: %s" % exe)
        return "ready"
    say("One short test question to Claude ...")
    ok, detail = answer_test(exe, run)
    if not ok:
        say("Claude did not answer (%s). Check the plan: the free plan has no Claude Code. Help: %s" % (detail, DOCS))
        return "no answer"
    say("Claude answers. Levels 2 and 3 are ready.")
    return "ready"
