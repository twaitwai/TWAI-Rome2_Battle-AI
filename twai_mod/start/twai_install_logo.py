"""twai_install_logo.py - IN3 (owner 21.11.2026): the TWAI logo on the folder and on a desktop icon.

The player sees only two buttons in the TWAI folder: "1 Install TWAI.bat" and "2 Start TWAI.bat". A .bat file cannot
carry a picture, a Windows shortcut can. So the installer
1. makes TWAI.ico (16 to 256 px) from the owner's picture TWAI.png next to this file (Pillow), when it is missing or
   older than the png,
2. gives the TWAI folder the logo as its folder icon (desktop.ini, hidden and system; the folder gets the read-only flag,
   which Windows needs for a folder icon and which changes nothing for writing into the folder),
3. asks once and then puts a shortcut "TWAI" with the logo on the desktop; it starts "2 Start TWAI.bat". An existing
   shortcut is saved again without a question, so it follows the TWAI folder when that moved.
Never raises: a missing logo only costs the picture. Switch IN3_ON, installer flag --no-logo.
"""
import ctypes
import os
import subprocess
import sys

IN3_ON = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PNG = os.path.join(HERE, "TWAI.png")
ICO = os.path.join(HERE, "TWAI.ico")
START_BAT = "2 Start TWAI.bat"
LINK_NAME = "TWAI Rome 2.lnk"   # LNK2 (owner 16.12.): own name next to "TWAI Attila.lnk" of the Attila port
OLD_LINK_NAMES = ("TWAI.lnk",)   # LNK2: the old name; renamed when it points into this TWAI folder
PS_TARGET = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
             "(New-Object -ComObject WScript.Shell).CreateShortcut($env:TWAI_LNK).TargetPath")
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
INI = "desktop.ini"
A_READONLY, A_HIDDEN, A_SYSTEM, A_NORMAL = 0x1, 0x2, 0x4, 0x80
# the shortcut values come in as environment variables, so no path needs quoting inside the command
PS_LINK = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:TWAI_LNK); $s.TargetPath = $env:TWAI_TARGET; "
           "$s.WorkingDirectory = $env:TWAI_WD; $s.IconLocation = $env:TWAI_ICON + ',0'; "
           "$s.Description = 'TWAI: Claude as field commander for Rome II'; $s.Save()")


def make_ico(png=PNG, ico=ICO):
    """'present', 'made', 'no image' or 'no pillow'."""
    if not os.path.isfile(png):
        return "present" if os.path.isfile(ico) else "no image"
    if os.path.isfile(ico) and os.path.getmtime(ico) >= os.path.getmtime(png):
        return "present"
    try:
        from PIL import Image
        im = Image.open(png).convert("RGBA")
        side = max(im.size)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(im, ((side - im.size[0]) // 2, (side - im.size[1]) // 2))
        sq.save(ico, sizes=[(s, s) for s in ICO_SIZES if s <= side] or [(side, side)])
        return "made"
    except Exception:   # noqa: BLE001 (Pillow missing or the picture unreadable)
        return "no pillow"


def _attrs():
    """(get, set) file attribute functions of Windows, None elsewhere."""
    if sys.platform != "win32":
        return None
    k = ctypes.windll.kernel32
    k.GetFileAttributesW.restype = ctypes.c_uint32
    return k.GetFileAttributesW, k.SetFileAttributesW


def folder_icon(root=ROOT, ico=ICO, attrs=None):
    """Writes <root>\\desktop.ini with the logo (path relative to the folder). 'set', 'present', 'no icon', 'error'."""
    attrs = attrs if attrs is not None else _attrs()
    if not os.path.isfile(ico) or attrs is None:
        return "no icon"
    get, put = attrs
    ini = os.path.join(root, INI)
    rel = os.path.relpath(ico, root)
    text = "[.ShellClassInfo]\r\nIconResource=%s,0\r\n" % rel
    try:
        old = None
        if os.path.isfile(ini):
            with open(ini, encoding="utf-8", errors="replace", newline="") as f:
                old = f.read()
        res = "present" if old == text else "set"
        if res == "set":
            if old is not None:
                put(ini, A_NORMAL)   # a hidden system file cannot be opened for writing
            with open(ini, "w", encoding="ascii", newline="") as f:
                f.write(text)
        put(ini, A_HIDDEN | A_SYSTEM)
        cur = get(root)
        if cur != 0xFFFFFFFF and not cur & A_READONLY:
            put(root, cur | A_READONLY)
        return res
    except Exception:   # noqa: BLE001
        return "error"


def desktop_dir():
    """The real desktop folder (also when OneDrive moved it), else ~\\Desktop."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:   # noqa: BLE001
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def make_shortcut(lnk, root=ROOT, ico=ICO, call=subprocess.call):
    """Saves the shortcut lnk -> <root>\\2 Start TWAI.bat with the logo. Returns the exit code of PowerShell."""
    env = dict(os.environ, TWAI_LNK=lnk, TWAI_TARGET=os.path.join(root, START_BAT), TWAI_WD=root, TWAI_ICON=ico)
    try:
        return call(["powershell", "-NoProfile", "-Command", PS_LINK], env=env)
    except Exception:   # noqa: BLE001 (no PowerShell)
        return 1


def read_target(lnk, run=subprocess.run):
    """LNK2: target path of a Windows shortcut, None when it cannot be read."""
    try:
        r = run(["powershell", "-NoProfile", "-Command", PS_TARGET], env=dict(os.environ, TWAI_LNK=lnk),
                capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(r, "returncode", 1) != 0:
        return None
    out = r.stdout if isinstance(r.stdout, str) else (r.stdout or b"").decode("utf-8", "replace")
    return out.lstrip("\ufeff").strip() or None


def _inside(path, folder):
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    try:
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


def migrate_link(desktop=None, root=ROOT, read=read_target):
    """LNK2: an old desktop shortcut (OLD_LINK_NAMES) that starts THIS TWAI folder gets the new name LINK_NAME (removed
    when the new one exists already). A shortcut of another folder (e.g. another TWAI copy) stays. Runs at every start
    (twai_packlocal main) and in the installer, so updated players get it by themselves. Returns 'renamed', 'removed',
    'none' or 'kept'; never raises."""
    res = "none"
    try:
        desk = desktop or desktop_dir()
        if not desk:
            return res
        new = os.path.join(desk, LINK_NAME)
        for name in OLD_LINK_NAMES:
            old = os.path.join(desk, name)
            if not os.path.isfile(old):
                continue
            target = read(old)
            if not target or not _inside(target, root):
                res = "kept"
                continue
            if os.path.isfile(new):
                os.remove(old)
                res = "removed"
            else:
                os.replace(old, new)
                res = "renamed"
    except OSError:
        pass
    return res


def guide(ask=input, tty=None, root=ROOT, png=PNG, ico=ICO, desktop=None, attrs=None, call=subprocess.call, say=print):
    """Logo icon, folder icon, desktop shortcut. Returns {'ico': .., 'folder': .., 'desktop': ..}."""
    import twai_install_claude as CL   # the same yes/no question as the Claude Code step
    tty = sys.stdin.isatty() if tty is None else tty
    migrate_link(desktop, root)   # LNK2: TWAI.lnk of this folder becomes "TWAI Rome 2.lnk"
    out = {"ico": make_ico(png, ico)}
    if out["ico"] == "made":
        say("Logo icon made: %s" % ico)
    out["folder"] = folder_icon(root, ico, attrs)
    if out["folder"] == "set":
        say("The TWAI folder shows the logo now (Windows may need a moment to redraw it).")
    lnk = os.path.join(desktop or desktop_dir(), LINK_NAME)
    if not os.path.isfile(ico):
        out["desktop"] = "no icon"
    elif os.path.isfile(lnk):
        out["desktop"] = "present" if make_shortcut(lnk, root, ico, call) == 0 else "error"
    elif not tty:
        out["desktop"] = "skipped"
    elif CL.yes(ask, "\nPut a TWAI icon with the logo on the desktop?"):
        ok = make_shortcut(lnk, root, ico, call) == 0 and os.path.isfile(lnk)
        out["desktop"] = "made" if ok else "error"
        say("Desktop icon TWAI made: a double click starts TWAI." if ok else "The desktop icon could not be made.")
    else:
        out["desktop"] = "skipped"
    return out
