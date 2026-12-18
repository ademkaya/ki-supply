# -*- coding: utf-8 -*-
"""Terminalde ok tuşlarıyla seçim listesi (yukarı/aşağı, Enter, Esc). Yalnız standart kütüphane kullanır.
Gerçek bir terminal (TTY) yoksa ya da tuş okunamazsa seçim yapılamaz; çağıran numaralı listeye döner."""
import os
import re
import shutil
import sys

UP, DOWN, PGUP, PGDN, HOME, END, ENTER, ESC = "up", "down", "pgup", "pgdn", "home", "end", "enter", "esc"


def is_interactive():
    """Girdi ve çıktı gerçek bir terminal mi? KI_SUPPLY_NO_MENU=1 ile kapatılır."""
    if os.environ.get("KI_SUPPLY_NO_MENU"):
        return False
    try:
        return _real_console(sys.stdin) and _real_console(sys.stdout)
    except (AttributeError, ValueError):
        return False


def _real_console(stream):
    """Gerçek bir konsol mu? Windows'ta NUL aygıtı (>NUL, <NUL, Git Bash'te /dev/null) isatty() için True döner; o zaman menü açılıp
    konsoldan tuş beklenir ve betik takılır. Windows'ta GetConsoleMode ile doğrulanır."""
    if not stream.isatty():
        return False
    if os.name != "nt":
        return True
    try:
        import ctypes
        import msvcrt
        mode = ctypes.c_uint()
        return bool(ctypes.windll.kernel32.GetConsoleMode(msvcrt.get_osfhandle(stream.fileno()), ctypes.byref(mode)))
    except (OSError, AttributeError, ValueError, ImportError):
        return False


def _read_key_windows():
    import msvcrt
    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0"):
        return {"H": UP, "P": DOWN, "I": PGUP, "Q": PGDN, "G": HOME, "O": END}.get(msvcrt.getwch())
    if ch == "\x03":
        raise KeyboardInterrupt
    if ch in ("\r", "\n"):
        return ENTER
    if ch in ("\x1b", "q", "Q"):
        return ESC
    return {"k": UP, "j": DOWN}.get(ch)


def _read_key_posix():
    """Terminal select() süresince cbreak kipinde olmalı (_terminal_mode); tuşlar arasında kip değişmez, böylece
    hızlı basılan ya da basılı tutulan tuşlar kaybolmaz."""
    import select
    fd = sys.stdin.fileno()
    b = os.read(fd, 1)
    if b == b"\x1b":
        if not select.select([fd], [], [], 0.05)[0]:
            return ESC
        seq = os.read(fd, 1).decode("ascii", "ignore")        # '[' ya da 'O'; art arda gelen tuşlar karışmasın diye tek tek okunur
        while seq[:1] in ("[", "O") and not (len(seq) > 1 and "@" <= seq[-1] <= "~"):
            if not select.select([fd], [], [], 0.05)[0]:
                break
            seq += os.read(fd, 1).decode("ascii", "ignore")
        return {"[A": UP, "OA": UP, "[B": DOWN, "OB": DOWN, "[5~": PGUP, "[6~": PGDN,
                "[H": HOME, "OH": HOME, "[1~": HOME, "[F": END, "OF": END, "[4~": END}.get(seq)
    if b in (b"\r", b"\n"):
        return ENTER
    if b == b"\x03":
        raise KeyboardInterrupt
    ch = b.decode("ascii", "ignore")
    if ch in ("q", "Q"):
        return ESC
    return {"k": UP, "j": DOWN}.get(ch)


class _terminal_mode:
    """POSIX: seçim süresince terminali cbreak kipine alır, çıkışta eski hâline döndürür (Windows'ta bir şey yapmaz)."""

    def __init__(self, active):
        self.active, self.old = active and os.name != "nt", None

    def __enter__(self):
        if self.active:
            import termios
            import tty
            fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(fd)
            tty.setcbreak(fd, termios.TCSADRAIN)
        return self

    def __exit__(self, *exc):
        if self.old is not None:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.old)


def read_key():
    """Bir tuş okur: up, down, pgup, pgdn, home, end, enter, esc (başka tuşlar None)."""
    return _read_key_windows() if os.name == "nt" else _read_key_posix()


def _fit(text, width):
    text = re.sub(r"[\r\n\t]", " ", str(text))   # hizalama boşlukları korunur (configure sütunları)
    return text if len(text) <= width else text[: max(width - 1, 1)] + "…"


def select(rows, title="", footer="", start=0, read=read_key, out=None, height=None, width=None):
    """rows: gösterilecek metinler. Dönüş: seçilen satırın sırası (0'dan) ya da None (Esc / iptal)."""
    out = out or sys.stdout
    if not rows:
        return None
    size = shutil.get_terminal_size((100, 24))
    width = (width or size.columns) - 1
    visible = max(3, min(len(rows), (height or size.lines) - (5 if title else 4) - (1 if footer else 0)))   # +2 satır çerçeve
    cur = min(max(start, 0), len(rows) - 1)
    top = 0
    drawn = 0
    if os.name == "nt":
        os.system("")                       # eski Windows konsolunda ANSI kaçış dizilerini açar
    # Beyaz çerçeve (tüm CLI çıktıları gibi; Adem kararı): iç genişlik en uzun satıra göre, terminale sığacak kadar
    try:
        "┌─│".encode(getattr(out, "encoding", None) or "utf-8")
        h, v, c = "─", "│", ("┌", "┐", "└", "┘")
    except (UnicodeEncodeError, LookupError):
        h, v, c = "-", "|", ("+", "+", "+", "+")
    inner = max(10, min(width - 4, max([len(title), len(footer)] + [len(r) + 2 for r in rows])))

    def white(t):
        return f"\x1b[97m{t}\x1b[0m"

    def boxed(text, hilite=False):
        t = _fit(text, inner)
        t = t + " " * max(0, inner - len(t))
        return white(v) + " " + (f"\x1b[7m{t}\x1b[0m" if hilite else t) + " " + white(v)

    def draw():
        nonlocal drawn, top
        if cur < top:
            top = cur
        elif cur >= top + visible:
            top = cur - visible + 1
        lines = [white(c[0] + h * (inner + 2) + c[1])]
        if title:
            lines.append(boxed(title))
        for i in range(top, min(top + visible, len(rows))):
            lines.append(boxed(f"{'>' if i == cur else ' '} {rows[i]}", i == cur))
        if footer:
            lines.append(boxed(footer))
        lines.append(white(c[2] + h * (inner + 2) + c[3]))
        if drawn:
            out.write(f"\x1b[{drawn}A\r")
        out.write("\x1b[J" + "\n".join(lines) + "\n")
        out.flush()
        drawn = len(lines)

    out.write("\x1b[?25l")                  # imleci gizle
    try:
        with _terminal_mode(read is read_key):
            draw()
            while True:
                key = read()
                if key == UP:
                    cur = max(0, cur - 1)
                elif key == DOWN:
                    cur = min(len(rows) - 1, cur + 1)        # sonda durur (basılı tutulunca başa sarmaz; sondaki "Daha fazla" satırı görünür kalır)
                elif key == PGUP:
                    cur = max(0, cur - visible)
                elif key == PGDN:
                    cur = min(len(rows) - 1, cur + visible)
                elif key == HOME:
                    cur = 0
                elif key == END:
                    cur = len(rows) - 1
                elif key == ENTER:
                    return cur
                elif key == ESC:
                    return None
                else:
                    continue
                draw()
    finally:
        out.write("\x1b[?25h")
        out.flush()


LEFT, RIGHT = "left", "right"
_OPT = re.compile(r"(?<![\w])(Enter|[a-zçğıöşü]) = ")


def parse_options(q):
    """Soru metnindeki 'x = etiket' seçeneklerini ayırır. Dönüş: (soru, [(tuş, etiket), ...]); Enter'ın tuşu ''."""
    ms = list(_OPT.finditer(q))
    if len(ms) < 2:
        return q, []
    opts = []
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(q)
        label = q[m.end():end].strip().rstrip(",;:").strip()
        if label.endswith(")") and label.count("(") < label.count(")"):
            label = label[:-1].rstrip(",;: ")
        label = label.rstrip("(").rstrip(",;: ")
        key = "" if m.group(1) == "Enter" else m.group(1)
        if all(o[0] != key for o in opts):
            opts.append((key, m.group(1), label))
    question = q[:ms[0].start()].rstrip().rstrip("(").rstrip()
    return question, opts


def read_inline_key():
    """Yatay seçim için bir tuş: left, right, enter, esc ya da küçük harf karakter."""
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            return {"K": LEFT, "M": RIGHT, "H": LEFT, "P": RIGHT}.get(msvcrt.getwch())
        if ch == "\x03":
            raise KeyboardInterrupt
        return {"\r": ENTER, "\n": ENTER, "\x1b": ESC, "\t": RIGHT}.get(ch, ch.lower())
    import select as _sel
    fd = sys.stdin.fileno()
    b = os.read(fd, 1)
    if b == b"\x1b":
        if not _sel.select([fd], [], [], 0.05)[0]:
            return ESC
        seq = os.read(fd, 2).decode("ascii", "ignore")
        return {"[D": LEFT, "OD": LEFT, "[C": RIGHT, "OC": RIGHT, "[A": LEFT, "[B": RIGHT}.get(seq)
    if b == b"\x03":
        raise KeyboardInterrupt
    return {b"\r": ENTER, b"\n": ENTER, b"\t": RIGHT}.get(b, b.decode("utf-8", "ignore").lower())


def inline_choice(question, opts, info=(), colorize=lambda t: t, key_colors=None, read=read_inline_key, out=None):
    """Bilgi satırları + soru + seçenekler tek beyaz çerçevede; ← → (Tab) gez, Enter seç, harf doğrudan seçer, Esc: 'i' varsa i, yoksa Enter.
    Dönüş: seçilen tuş ('' = Enter seçeneği)."""
    import textwrap
    out = out or sys.stdout
    key_colors = key_colors or {}
    width = shutil.get_terminal_size((100, 24)).columns - 5
    ansi = re.compile(r"\x1b\[[0-9;]*m")
    body = []
    for ln in list(info) + ([question] if question else []):
        body += textwrap.wrap(ln, width, subsequent_indent="  ", break_on_hyphens=False) or [""]
    body = [colorize(b) for b in body]
    cur = next((i for i, o in enumerate(opts) if o[0] == ""), 0)

    def opt_lines():
        cells = []
        for i, (key, shown, label) in enumerate(opts):
            if i == cur:
                cells.append(f"\x1b[7m {shown} = {label} \x1b[0m")
            else:
                c = key_colors.get(shown)
                cells.append(f" \x1b[{c}m{shown}\x1b[0m = {label} " if c else f" {shown} = {label} ")
        rows, row = [], ""
        for c in cells:                                   # sığmazsa alt satıra
            if row and len(ansi.sub("", row + "  " + c)) > width:
                rows.append(row)
                row = c
            else:
                row = row + ("  " if row else "") + c
        return rows + [row]

    def draw():
        lines = body + opt_lines()
        w = max(len(ansi.sub("", x)) for x in lines)
        white = lambda t: f"\x1b[97m{t}\x1b[0m"
        txt = [white("┌" + "─" * (w + 2) + "┐")]
        txt += [white("│") + " " + x + " " * (w - len(ansi.sub("", x))) + " " + white("│") for x in lines]
        txt += [white("└" + "─" * (w + 2) + "┘")]
        out.write("\n".join(txt) + "\n")
        out.flush()
        return len(txt)

    keys = {o[0]: o[0] for o in opts if o[0]}
    with _terminal_mode(True):
        n = draw()
        while True:
            k = read()
            if k == LEFT:
                cur = (cur - 1) % len(opts)
            elif k == RIGHT:
                cur = (cur + 1) % len(opts)
            elif k == ENTER:
                choice = opts[cur][0]
                break
            elif k == ESC:
                choice = "i" if "i" in keys else ""
                break
            elif k in keys:
                choice = k
                break
            else:
                continue
            out.write(f"\x1b[{n}A\r\x1b[J")
            n = draw()
    sel = next(o for o in opts if o[0] == choice)
    out.write(f"> {sel[1]} = {sel[2]}\n")
    out.flush()
    return choice
