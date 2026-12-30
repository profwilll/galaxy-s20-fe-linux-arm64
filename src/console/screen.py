"""Portrait layout. A button's painted rectangle is also its touch target."""
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from controls import WIDTH, HEIGHT
from terminal import CELL

BG, TILE, PANEL, LINE = "#080e16", "#162331", "#101c29", "#243448"
TEXT, SUB, QUIET = "#eff5fc", "#afc1d7", "#90a5bc"
MINT, MOSS, SKY, WARN = "#69e7ba", "#143833", "#8dbfff", "#ffab96"
PAGE = 7
TOP = 226
BLACK = (8, 14, 22)
FONTS = Path("/usr/share/fonts/truetype/dejavu")


@lru_cache(maxsize=64)
def font(size, bold=False, mono=False):
    name = "DejaVuSans" + ("Mono" if mono else "") + ("-Bold" if bold else "")
    return ImageFont.truetype(str(FONTS / (name + ".ttf")), size, layout_engine=ImageFont.Layout.BASIC)


def fit(text, face, width):
    if face.getlength(text) <= width:
        return text
    while text and face.getlength(text + "…") > width:
        text = text[:-1]
    return text + "…"


def grid(keyboard, compact):
    cell_w, cell_h, point, cols = (13, 27, 21, 80) if compact else (17, 36, 29, 60)
    rows = ((1384 if keyboard else 2180) - TOP) // cell_h
    return rows, cols, cell_w, cell_h, point


@dataclass(frozen=True)
class Button:
    name: str
    box: tuple

    def hit(self, x, y):
        l, t, r, b = self.box
        return l <= x < r and t <= y < b


class Canvas:
    def __init__(self, pressed=None, now=None, charge=None):
        self.image = Image.new("RGB", (WIDTH, HEIGHT), BG)
        self.d = ImageDraw.Draw(self.image)
        self.buttons = []
        self.pressed = pressed
        if now is None:
            now = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%H:%M")
        self.text(57, 68, now, 34, SUB, True)
        if charge is None:
            try:
                charge = int(Path("/sys/class/power_supply/battery/capacity").read_text())
            except (ValueError, OSError):
                pass
        if charge is not None and 0 <= charge <= 100:
            self.text(929, 67, f"{charge}%", 32, SUB, True, "rm")
            self.d.rounded_rectangle((948, 49, 1015, 83), 9, outline=SUB, width=3)
            self.d.rounded_rectangle((1019, 58, 1024, 74), 2, fill=SUB)
            if charge >= 3:
                self.d.rounded_rectangle((955, 56, 955 + int(.53 * charge), 76), 4,
                                         fill=MINT if charge > 15 else WARN)

    def text(self, x, y, msg, size=40, color=TEXT, bold=False, anchor="lm", mono=False, width=0):
        face = font(size, bold, mono)
        if width:
            msg = fit(msg, face, width)
        self.d.text((x, y), msg, font=face, fill=color, anchor=anchor)

    def target(self, name, box, color=TILE, radius=30):
        self.buttons.append(Button(name, box))
        self.d.rounded_rectangle(box, radius, fill=color,
                                 outline=MINT if name == self.pressed else None, width=5)

    def button(self, name, box, label, color=TILE, ink=TEXT, size=39):
        self.target(name, box, color)
        l, t, r, b = box
        self.text((l+r)//2, (t+b)//2-2, label, size, ink, True, "mm", width=r-l-20)

    def lock_icon(self, x, y, size=1, color=MINT):
        def rect(l, t, r, b):
            return (x+l*size, y+t*size, x+r*size, y+b*size)
        self.d.arc(rect(-18, -31, 18, 12), 180, 360, fill=color, width=6*size)
        for offset in (-15, 15):
            self.d.line(rect(offset, -11, offset, -4), fill=color, width=6*size)
        self.d.rounded_rectangle(rect(-25, -8, 25, 31), 8*size, fill=color)
        self.d.ellipse(rect(-5, 5, 5, 15), fill=MOSS)
        self.d.line(rect(0, 11, 0, 20), fill=MOSS, width=4*size)

    def header(self, back, title, subtitle):
        if back:
            self.button("back", (50, 153, 285, 278), "‹  Voltar", TILE, SUB, 38)
        else:
            self.d.rounded_rectangle((50, 153, 176, 278), 36, fill=MOSS)
            self.text(113, 206, "›_", 66, MINT, True, "mm", True)
            self.text(210, 215, "S20 FE   /   Debian", 38, SUB, True)
        self.target("lock", (878, 153, 1030, 278), MOSS)
        self.lock_icon(954, 215)
        self.text(50, 376, title, 78 if not back else 57, TEXT, True, width=980)
        self.text(53, 470, subtitle, 38, SUB)
        self.d.line((50, 536, 1030, 536), fill=LINE, width=2)

    def locked(self, count, enrolled, warning="", wait=0):
        self.d.ellipse((398, 238, 682, 522), fill="#0d2426")
        self.d.ellipse((431, 271, 649, 489), fill=MOSS)
        self.lock_icon(540, 380, 2)
        self.text(540, 644, "S20 FE   /   DEBIAN", 39, MINT, True, "mm")
        if not enrolled:
            self.text(540, 827, "Terminal local", 80, TEXT, True, "mm")
            self.text(540, 966, "Crie um PIN para abrir os projetos.", 43, SUB, False, "mm")
            self.d.rounded_rectangle((64, 1160, 1016, 1672), 46, fill=PANEL)
            self.text(117, 1261, "1    Entre no S20 pelo Termius.", 42, TEXT, True)
            self.text(117, 1381, "2    Execute", 42, TEXT, True)
            self.text(430, 1376, "hub pin", 48, MINT, True, mono=True)
            self.text(117, 1510, "3    Digite seu PIN duas vezes.", 42, TEXT, True)
            self.text(205, 1598, "Use seis dígitos só para a tela.", 39, SUB)
            self.text(540, 1885, "O menu será liberado após a configuração.", 36, QUIET, False, "mm")
            self.button("sleep", (201, 2070, 879, 2238), "Apagar tela", TILE, SUB)
            return
        self.text(540, 786, "Digite seu PIN", 81, TEXT, True, "mm")
        for i in range(6):
            x = 310 + i*92
            self.d.ellipse((x-21, 917, x+21, 959), fill=MINT if i < count else LINE)
        if wait or warning:
            label = f"Tente de novo em {wait} s" if wait else warning
            self.text(540, 1038, label, 41, WARN, True, "mm")
        for i, digit in enumerate("123456789_0<"):
            x, y = 82 + (i % 3)*313, 1144 + (i // 3)*250
            box = (x, y, x+290, y+216)
            if digit == "_":
                self.button("sleep", box, "Apagar tela", BG, SUB, 35)
            elif not wait:
                self.button("del" if digit == "<" else digit, box,
                            "⌫" if digit == "<" else digit, PANEL, TEXT, 78 if digit != "<" else 54)
        self.text(540, 2268, "Para trocar o PIN, use hub pin no Termius.", 34, QUIET, False, "mm")

    def projects(self, entries, page):
        total = len(entries)
        pages = max(1, (total + PAGE-1)//PAGE)
        count = sum(item[2] for item in entries)
        sessions = "1 sessão aberta" if count == 1 else f"{count} sessões abertas"
        self.header(False, "Projetos", f"{total} na memória do S20    ·    {sessions}")
        if not total:
            self.text(540, 1200, "Nenhum projeto em ~/work", 50, SUB, anchor="mm")
        start = page*PAGE
        for i, (title, branch, live) in enumerate(entries[start:start+PAGE]):
            y = 572 + i*207
            self.target("project/" + str(start+i), (46, y, 1034, y+187), PANEL, 34)
            self.d.rounded_rectangle((76, y+39, 182, y+147), 28, fill=MOSS if live else LINE)
            self.text(129, y+92, f"{start+i+1:02}", 41, MINT if live else SUB, True, "mm", True)
            self.text(216, y+60, title, 44, TEXT, True, width=726)
            label = (f"{live} aberta" + ("s" if live > 1 else "") + "   ·   " if live else "")
            self.text(219, y+127, label+branch, 35, MINT if live else SUB, mono=True, width=702)
            self.text(976, y+85, "›", 73, MINT if live else QUIET, False, "mm")
        if page:
            self.button("prev", (46, 2072, 408, 2225), "‹  Anterior", TILE, TEXT, 38)
        self.text(540, 2148, f"{page+1} / {pages}", 37, SUB, True, "mm")
        if page+1 < pages:
            self.button("next", (672, 2072, 1034, 2225), "Próxima  ›", MOSS, MINT, 38)
        self.text(540, 2302, "Toque em um projeto para começar", 34, QUIET, False, "mm")

    def actions(self, project, branch, actions, live, note="", account=None):
        self.header(True, project, fit(branch, font(38), 968))
        self.text(54, 645, "Ferramentas", 55, TEXT, True)
        if account:
            self.text(1026, 645, f"Supabase · Conta {account}", 37, MINT, True, "rm", width=530)
        for i, action in enumerate(actions):
            y = 724 + i*252
            is_open = action.key in live
            self.target("open/" + action.key, (46, y, 1034, y+224), PANEL, 38)
            tag = {"shell": ">_", "codex": "{}", "git": "±", "copilot": "<>", "dev": "▶"}
            self.d.rounded_rectangle((82, y+48, 207, y+176), 36, fill=MOSS if is_open else LINE)
            self.text(144, y+108, tag[action.key], 58, MINT if is_open else SKY, True, "mm", True)
            self.text(247, y+72, action.title, 53, TEXT, True)
            self.text(248, y+150, "Retomar sessão" if is_open else action.detail,
                      35, MINT if is_open else SUB, width=681)
            self.text(972, y+107, "›", 76, MINT if is_open else QUIET, False, "mm")
        if note:
            self.text(540, 2060, note, 36, WARN, True, "mm", width=982)
        self.text(540, 2188, "Voltar mantém a sessão aberta.", 39, SUB, False, "mm")
        self.text(540, 2260, "Você pode retomá-la pelo Termius.", 37, QUIET, False, "mm")

    def terminal(self, term, keyboard, shown, compact, history):
        self.button("back", (32, 110, 257, 213), "‹  Voltar", TILE, SUB, 35)
        self.text(293, 133, term.action.title, 37, TEXT, True, width=568)
        self.text(294, 185, term.path.name, 30, SUB, width=568)
        self.target("lock", (902, 110, 1048, 213), MOSS)
        self.lock_icon(975, 159)
        rows, cols, cell_w, cell_h, point = grid(shown, compact)
        left = (WIDTH - cols * cell_w)//2
        cells = term.snapshot()
        for row in range(rows):
            y = TOP + row * cell_h
            data = cells[row*cols*CELL.size:(row+1)*cols*CELL.size]
            render_row(self.image, data, left, y, cell_w, cell_h, point)
        y = 1391 if shown else 2193
        self.d.line((24, y-10, 1056, y-10), fill=LINE, width=2)
        if history:
            bar = [("history", "Sair do histórico"), ("up", "PgUp"), ("down", "PgDn")]
        else:
            bar = [("keyboard", "Ocultar" if shown else "Teclado"),
                   ("size", "60 colunas" if compact else "80 colunas"), ("history", "Histórico")]
        for i, (key, label) in enumerate(bar):
            x = 18 + i*351
            self.button(key, (x, y+6, x+340, y+113), label, PANEL, MINT if i == 0 else SUB, 33)
        if not shown:
            return
        for index, row in enumerate(keyboard.rows()):
            start = 11
            step = (WIDTH-2*start)/sum(weight for _, weight in row)
            offset = 0
            y = 1527 + index*136
            for key, weight in row:
                x = round(start + offset * step) + 5
                offset += weight
                right = round(start + offset * step) - 5
                color, ink = (TILE, TEXT) if len(key) == 1 else (LINE, SUB)
                label = key
                if key == "Shift":
                    label = ("1/2" if keyboard.shift else "2/2") if keyboard.symbols else "⇧"
                if key in ("←", "↑", "↓", "→", "⌫", "Esc", "Tab"):
                    color, ink = LINE, SUB
                if key == "Enter" or (key == "Shift" and keyboard.shift) or (key == "Ctrl" and keyboard.control):
                    color, ink = MINT, BG
                box = (x, y, right, y+124)
                self.target("key/" + key, box, color, 20)
                self.text((x+right)//2, y+60, label, 55 if len(label) == 1 else 36,
                          ink, len(label) > 1, "mm", width=right-x-8)

    def hit(self, x, y):
        return next((b.name for b in self.buttons if b.hit(x, y)), None)


@lru_cache(maxsize=1024)
def glyph(text, cell_w, cell_h, point, bold):
    # Cache only glyph masks. Whole rows could retain terminal output after lock.
    tile = Image.new("L", (cell_w, cell_h))
    face = font(point, bold, True)
    ImageDraw.Draw(tile).text((0, cell_h-7), text, font=face, fill=255, anchor="ls")
    return tile


def render_row(image, data, left, y, cell_w, cell_h, point):
    wide = False
    for i, cell in enumerate(CELL.iter_unpack(data)):
        if wide:
            wide = False
            continue
        wide = cell[12] == 2
        width = cell_w * (2 if wide else 1)
        x = left + i*cell_w
        fg, bg, style = cell[6:9], cell[9:12], cell[13]
        if style & 4:
            bg, fg = (105, 231, 186), BLACK
        if bg != BLACK:
            image.paste(bg, (x, y, x+width, y+cell_h))
        if cell[0] not in (0, 32):
            text = "".join(chr(c) for c in cell[:6] if 32 <= c <= 0x10ffff and not 0xd800 <= c <= 0xdfff)
            mask = glyph(text, width, cell_h, point, bool(style & 1))
            image.paste(fg, (x, y, x+width, y+cell_h), mask)
        if style & 2:
            image.paste(fg, (x, y+cell_h-4, x+width, y+cell_h-2))
