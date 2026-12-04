"""twai_luacheck.py - Lua 5.1 syntax check without a Lua interpreter (the development PC
has none, and the Python package lupa has no build for its Python). A lexer and a recursive descent parser after the
grammar of the Lua 5.1 manual (section 8) report the first error the game's Lua would raise when it loads the chunk,
with its line. Also what Lua 5.1 rejects while it compiles: '...' outside a vararg function, an assignment to a call
or to a parenthesized expression, a call whose '(' starts a new line (ambiguous syntax), break outside a loop, break
or return that is not the last statement of its block, goto and labels (Lua 5.2), a nested [[ inside a level 0 long
string or comment, a decimal escape above 255, malformed numbers. Meaning is not checked (globals, calls, types).
Used by twai_packbuild.check_pack for every Lua file of a pack, so a broken hook line never reaches the game.
Start: python twai_dev\\tools\\twai_luacheck.py <file.lua> [...]   (exit code = number of files with an error)
"""
import re
import sys

KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local", "nil",
            "not", "or", "repeat", "return", "then", "true", "until", "while"}
SYMBOLS = ("...", "..", "==", "~=", "<=", ">=", "+", "-", "*", "/", "%", "^", "#", "<", ">", "=", "(", ")", "{", "}",
           "[", "]", ";", ":", ",", ".")
BINOPS = {"+", "-", "*", "/", "%", "^", "..", "==", "~=", "<", "<=", ">", ">=", "and", "or"}
LONG_OPEN = re.compile(r"\[(=*)\[")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUMBER = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|0[xX][0-9a-fA-F]+")


class LuaSyntaxError(Exception):
    pass


def _long_bracket(src, i, level, line, what):
    """End index (after the closing bracket) and the new line count of a long string or comment that starts at i
    (i = index after the opening bracket)."""
    close = "]" + "=" * level + "]"
    j = src.find(close, i)
    if j < 0:
        raise LuaSyntaxError("line %d: unfinished long %s" % (line, what))
    if level == 0:
        k = src.find("[[", i, j)
        if k >= 0:   # Lua 5.1 (LUA_COMPAT_LSTR 1): an inner [[ in a level 0 long bracket is an error
            raise LuaSyntaxError("line %d: nesting of [[...]] is deprecated" % (line + src.count("\n", i, k)))
    return j + len(close), line + src.count("\n", i, j)


def tokens(src):
    """[(kind, value, line, end line)], kind = name, number, string, kw, sym; the last one is ('eof', '', line, line)."""
    out = []
    i, n, line = 0, len(src), 1
    if src.startswith("#"):   # a first line starting with # is skipped, like lua.c does
        j = src.find("\n")
        i = n if j < 0 else j
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c in " \t\r\f\v":
            i += 1
            continue
        if src.startswith("--", i):
            m = LONG_OPEN.match(src, i + 2)
            if m:
                i, line = _long_bracket(src, m.end(), len(m.group(1)), line, "comment")
            else:
                j = src.find("\n", i)
                i = n if j < 0 else j
            continue
        if c == "[":
            m = LONG_OPEN.match(src, i)
            if m:
                start = line
                i, line = _long_bracket(src, m.end(), len(m.group(1)), line, "string")
                out.append(("string", "[[...]]", start, line))
                continue
            if src.startswith("[=", i):
                raise LuaSyntaxError("line %d: invalid long string delimiter" % line)
        if c in "\"'":
            j = i + 1
            while True:
                if j >= n:
                    raise LuaSyntaxError("line %d: unfinished string" % line)
                d = src[j]
                if d == c:
                    break
                if d in "\r\n":
                    raise LuaSyntaxError("line %d: unfinished string" % line)
                if d == "\\":
                    j += 1
                    if j >= n:
                        raise LuaSyntaxError("line %d: unfinished string" % line)
                    if src[j] == "\n":
                        line += 1
                    elif src[j] == "\r":
                        if src.startswith("\r\n", j):
                            j += 1
                        line += 1
                    elif src[j].isdigit():
                        m = re.match(r"\d{1,3}", src[j:j + 3])
                        if int(m.group(0)) > 255:
                            raise LuaSyntaxError("line %d: escape sequence too large" % line)
                        j += len(m.group(0)) - 1
                j += 1
            out.append(("string", src[i + 1:j], line, line))
            i = j + 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i
            while j < n and (src[j].isdigit() or src[j] == "."):
                j += 1
            if j < n and src[j] in "eE":
                j += 1
                if j < n and src[j] in "+-":
                    j += 1
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            text = src[i:j]
            if not NUMBER.fullmatch(text):
                raise LuaSyntaxError("line %d: malformed number near '%s'" % (line, text))
            out.append(("number", text, line, line))
            i = j
            continue
        m = NAME.match(src, i)
        if m:
            word = m.group(0)
            if word == "goto":
                raise LuaSyntaxError("line %d: goto is Lua 5.2, not 5.1" % line)
            out.append(("kw" if word in KEYWORDS else "name", word, line, line))
            i = m.end()
            continue
        for s in SYMBOLS:
            if src.startswith(s, i):
                if s == ":" and src.startswith("::", i):
                    raise LuaSyntaxError("line %d: labels (::name::) are Lua 5.2, not 5.1" % line)
                out.append(("sym", s, line, line))
                i += len(s)
                break
        else:
            raise LuaSyntaxError("line %d: unexpected character %r" % (line, c))
    out.append(("eof", "", line, line))
    return out


class _Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0
        self.vararg = [True]   # the main chunk is a vararg function
        self.loops = [0]       # open loops per function

    def peek(self, k=0):
        return self.t[min(self.i + k, len(self.t) - 1)]

    def check(self, value):
        tok = self.t[self.i]
        return tok[0] in ("kw", "sym") and tok[1] == value

    def accept(self, value):
        if self.check(value):
            self.i += 1
            return True
        return False

    def error(self, msg):
        tok = self.t[self.i]
        raise LuaSyntaxError("line %d: %s near '%s'" % (tok[2], msg, tok[1] if tok[0] != "eof" else "<eof>"))

    def expect(self, value):
        if not self.accept(value):
            self.error("'%s' expected" % value)

    def name(self):
        if self.t[self.i][0] != "name":
            self.error("<name> expected")
        self.i += 1

    def block_follow(self):
        tok = self.t[self.i]
        return tok[0] == "eof" or (tok[0] == "kw" and tok[1] in ("else", "elseif", "end", "until"))

    def chunk(self):
        self.block()
        if self.t[self.i][0] != "eof":
            self.error("'<eof>' expected")

    def block(self):
        while not self.block_follow():
            if self.accept("return"):
                if not self.block_follow() and not self.check(";"):
                    self.explist()
                self.accept(";")
                return   # last statement: the caller expects the end of the block
            if self.check("break"):
                if not self.loops[-1]:
                    self.error("no loop to break")
                self.i += 1
                self.accept(";")
                return
            self.statement()
            self.accept(";")

    def loop_block(self):
        self.loops[-1] += 1
        self.block()
        self.loops[-1] -= 1

    def statement(self):
        tok = self.t[self.i]
        if tok[0] == "kw":
            v = tok[1]
            if v == "if":
                self.i += 1
                self.exp()
                self.expect("then")
                self.block()
                while self.accept("elseif"):
                    self.exp()
                    self.expect("then")
                    self.block()
                if self.accept("else"):
                    self.block()
                self.expect("end")
            elif v == "while":
                self.i += 1
                self.exp()
                self.expect("do")
                self.loop_block()
                self.expect("end")
            elif v == "do":
                self.i += 1
                self.block()
                self.expect("end")
            elif v == "for":
                self.i += 1
                self.name()
                if self.accept("="):
                    self.exp()
                    self.expect(",")
                    self.exp()
                    if self.accept(","):
                        self.exp()
                elif self.check(",") or self.check("in"):
                    while self.accept(","):
                        self.name()
                    self.expect("in")
                    self.explist()
                else:
                    self.error("'=' or 'in' expected")
                self.expect("do")
                self.loop_block()
                self.expect("end")
            elif v == "repeat":
                self.i += 1
                self.loop_block()
                self.expect("until")
                self.exp()
            elif v == "function":
                self.i += 1
                self.name()
                while self.accept("."):
                    self.name()
                if self.accept(":"):
                    self.name()
                self.funcbody()
            elif v == "local":
                self.i += 1
                if self.accept("function"):
                    self.name()
                    self.funcbody()
                else:
                    self.name()
                    while self.accept(","):
                        self.name()
                    if self.accept("="):
                        self.explist()
            else:
                self.error("unexpected symbol")
            return
        kind = self.suffixedexp()
        if kind == "call" and not (self.check("=") or self.check(",")):
            return   # a call statement
        if kind not in ("name", "index"):   # anything else must be an assignment to variables
            self.error("syntax error (only a variable can be assigned)")
        while self.accept(","):
            if self.suffixedexp() not in ("name", "index"):
                self.error("syntax error (only a variable can be assigned)")
        self.expect("=")
        self.explist()

    def funcbody(self):
        self.expect("(")
        vararg = False
        if not self.check(")"):
            while True:
                if self.accept("..."):
                    vararg = True
                    break
                if self.t[self.i][0] != "name":
                    self.error("<name> or '...' expected")
                self.i += 1
                if not self.accept(","):
                    break
        self.expect(")")
        self.vararg.append(vararg)
        self.loops.append(0)
        self.block()
        self.expect("end")
        self.vararg.pop()
        self.loops.pop()

    def explist(self):
        self.exp()
        while self.accept(","):
            self.exp()

    def exp(self):
        self.operand()
        while True:
            tok = self.t[self.i]
            if (tok[0] == "sym" and tok[1] in BINOPS) or (tok[0] == "kw" and tok[1] in ("and", "or")):
                self.i += 1
                self.operand()
            else:
                return

    def operand(self):
        while True:
            tok = self.t[self.i]
            if (tok[0] == "sym" and tok[1] in ("-", "#")) or (tok[0] == "kw" and tok[1] == "not"):
                self.i += 1
            else:
                break
        tok = self.t[self.i]
        if tok[0] in ("number", "string") or (tok[0] == "kw" and tok[1] in ("nil", "true", "false")):
            self.i += 1
        elif self.check("..."):
            if not self.vararg[-1]:
                self.error("cannot use '...' outside a vararg function")
            self.i += 1
        elif self.check("{"):
            self.table()
        elif self.accept("function"):
            self.funcbody()
        else:
            self.suffixedexp()

    def suffixedexp(self):
        tok = self.t[self.i]
        if tok[0] == "name":
            self.i += 1
            kind = "name"
        elif self.accept("("):
            self.exp()
            self.expect(")")
            kind = "paren"
        else:
            self.error("unexpected symbol")
        while True:
            tok = self.t[self.i]
            if self.accept("."):
                self.name()
                kind = "index"
            elif self.accept("["):
                self.exp()
                self.expect("]")
                kind = "index"
            elif self.accept(":"):
                self.name()
                self.args()
                kind = "call"
            elif self.check("(") or self.check("{") or tok[0] == "string":
                self.args()
                kind = "call"
            else:
                return kind

    def args(self):
        tok = self.t[self.i]
        if tok[0] == "string":
            self.i += 1
        elif self.check("{"):
            self.table()
        elif self.check("("):
            if tok[2] != self.t[self.i - 1][3]:
                self.error("ambiguous syntax (function call x new statement)")
            self.i += 1
            if not self.check(")"):
                self.explist()
            self.expect(")")
        else:
            self.error("function arguments expected")

    def table(self):
        self.expect("{")
        while not self.check("}"):
            if self.accept("["):
                self.exp()
                self.expect("]")
                self.expect("=")
                self.exp()
            elif self.t[self.i][0] == "name" and self.peek(1)[0] == "sym" and self.peek(1)[1] == "=":
                self.i += 2
                self.exp()
            else:
                self.exp()
            if not (self.accept(",") or self.accept(";")):
                break
        self.expect("}")


def check(src):
    """None when src (str or bytes, Latin-1) is a valid Lua 5.1 chunk, else 'line N: message'."""
    if isinstance(src, bytes):
        src = src.decode("latin-1")
    try:
        _Parser(tokens(src)).chunk()
    except LuaSyntaxError as e:
        return str(e)
    except RecursionError:
        return "nesting too deep for the checker"
    return None


def main(argv):
    bad = 0
    for path in argv:
        with open(path, "rb") as f:
            err = check(f.read())
        print(("OK    " if err is None else "ERROR ") + path + ("" if err is None else "  " + err))
        bad += err is not None
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
