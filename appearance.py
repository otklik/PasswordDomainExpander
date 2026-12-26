from dataclasses import dataclass
from pathlib import Path
import os
import tkinter as tk
from tkinter import font, ttk


@dataclass(frozen=True)
class Palette:
    background: str
    sidebar: str
    surface: str
    stripe: str
    border: str
    hover: str
    text: str
    muted: str
    accent: str
    on_accent: str
    selected: str
    warning: str
    error: str


LATTE = Palette(
    "#eff1f5", "#e6e9ef", "#fafbfe", "#f4f6fb", "#ccd0da", "#dce0ec",
    "#343951", "#555d75", "#1857cd", "#ffffff", "#dce7fe",
    "#885612", "#a61d49",
)
MOCHA = Palette(
    "#1e1e2e", "#181825", "#242437", "#28283c", "#36364d", "#393952",
    "#cdd6f4", "#a6adc8", "#89b4fa", "#171b2c", "#303f60",
    "#f9e2af", "#f38ba8",
)


def system_dark():
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, "AppsUseLightTheme")[0] != 1
    except (ImportError, OSError):
        return True


def user_dir():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "PasswordDomainExpander"


def window_caption(window, colors):
    """Match the native Windows 11 title bar to the current palette."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    try:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        set_attribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
        frame = int(window.wm_frame(), 0)
        for attribute, hex_color in ((35, colors.sidebar), (36, colors.text)):
            color = wintypes.DWORD(int.from_bytes(bytes.fromhex(hex_color[1:]), "little"))
            set_attribute(frame, attribute, ctypes.byref(color), ctypes.sizeof(color))
    except (AttributeError, OSError, ValueError, tk.TclError):
        return


def make_fonts(root):
    families = {family.casefold() for family in font.families(root)}
    family = next((name for name in ("Segoe UI Variable Text", "Segoe UI", "Noto Sans")
                   if name.casefold() in families), font.nametofont("TkDefaultFont", root=root).actual("family"))
    return {
        role: font.Font(root=root, family=family, size=size, weight=weight)
        for role, size, weight in (
            ("body", 11, "normal"), ("small", 9, "normal"), ("button", 10, "bold"),
            ("nav", 11, "normal"), ("nav_active", 11, "bold"),
            ("title", 24, "bold"), ("brand", 12, "bold"),
            ("group", 8, "bold"),
            ("empty", 17, "bold"), ("metric", 21, "bold"),
        )
    }


def apply_styles(root):
    p = root.colors
    s = root.style
    f = root.fonts
    root.configure(background=p.background)
    s.configure(".", background=p.background, foreground=p.text, fieldbackground=p.surface,
                bordercolor=p.border, lightcolor=p.border, darkcolor=p.border, font=f["body"])
    s.configure("Rail.TFrame", background=p.sidebar)
    s.configure("Surface.TFrame", background=p.surface)
    s.configure("Divider.TFrame", background=p.border)
    s.configure("Brand.TLabel", background=p.stripe, foreground=p.text, font=f["brand"])
    s.configure("Group.TLabel", background=p.sidebar, foreground=p.muted, font=f["group"])
    s.configure("Title.TLabel", font=f["title"])
    s.configure("Muted.TLabel", foreground=p.muted)
    s.configure("Footer.TLabel", foreground=p.muted, font=f["small"])
    s.configure("EmptyTitle.TLabel", background=p.surface, font=f["empty"])
    s.configure("EmptyNote.TLabel", background=p.surface, foreground=p.muted)
    s.configure("MetricName.TLabel", background=p.surface, foreground=p.muted, font=f["small"])
    for role, color in (("Total", p.text), ("Copies", p.accent), ("Pending", p.warning), ("Invalid", p.error)):
        s.configure(role + ".TLabel", background=p.surface, foreground=color, font=f["metric"])
    s.configure("TButton", font=f["button"], padding=(12, 8))
    s.configure("Nav.TButton", font=f["nav"], padding=(12, 5), anchor="w")
    s.configure("Current.TButton", font=f["nav_active"], padding=(12, 5), anchor="w")
    s.configure("Language.TButton", padding=(7, 5))
    s.configure("SelectedLanguage.TButton", padding=(7, 5))
    for style in ("TButton", "Accent.TButton", "SurfaceAccent.TButton", "Nav.TButton",
                  "Current.TButton", "Language.TButton", "SelectedLanguage.TButton"):
        s.map(style, foreground=[("disabled", p.muted)])
    s.configure("Rail.TCheckbutton", background=p.sidebar, padding=(5, 3))
    s.configure("TCheckbutton", padding=(5, 3))
    s.configure("TEntry", padding=(7, 6), insertcolor=p.text, selectbackground=p.selected,
                selectforeground=p.text)
    s.map("TEntry", bordercolor=[("focus", p.accent)], fieldbackground=[("readonly", p.surface)])
    s.configure("TCombobox", padding=(10, 7), postoffset=(0, root.px(3), 0, 0))
    s.map("TCombobox", foreground=[("disabled", p.muted)], selectbackground=[("readonly", p.surface)],
          selectforeground=[("readonly", p.text)])
    s.configure("ComboboxPopdownFrame", background=p.surface, borderwidth=0, relief="flat")
    for orient in ("Horizontal", "Vertical"):
        prefix = orient.lower()
        style = orient + ".TScrollbar"
        s.layout(style, [(prefix + ".trough", {"sticky": "nswe", "children": [
            (prefix + ".thumb", {"sticky": "nswe", "expand": "1"}),
        ]})])
        s.configure(style, background=p.border, troughcolor=p.surface, borderwidth=0,
                    lightcolor=p.border, darkcolor=p.border, arrowsize=8)
        s.map(style, background=[("active", p.muted)])
    s.configure("Treeview", background=p.surface, borderwidth=0, relief="flat",
                rowheight=f["body"].metrics("linespace") + 16)
    s.configure("Treeview.Heading", padding=(10, 9), relief="flat", borderwidth=0,
                font=f["button"], background=p.stripe, foreground=p.muted)
    s.map("Treeview.Heading", background=[("active", p.hover)])
    s.map("Treeview", background=[("selected", p.selected)], foreground=[("selected", p.text)])
    root.option_add("*TEntry.font", f["body"])
    root.option_add("*TCombobox.font", f["body"])
    root.option_add("*Text.background", p.surface)
    root.option_add("*Text.foreground", p.text)
    root.option_add("*Text.insertBackground", p.text)
    root.option_add("*Text.selectBackground", p.selected)
    rounded_styles(root)
    combobox_style(root)
    checkbox_style(root)


def rounded_styles(root):
    """Stretch the middle of solid antialiased tiles and keep their corners fixed."""
    p = root.colors
    s = root.style

    def tile(name, color, surface, outline=None, *, focused=False):
        radius, size = 9, 48
        if name not in root.tiles:
            root.tiles[name] = tk.PhotoImage(master=root, width=size, height=size)
        image = root.tiles[name]
        inside, outside = bytes.fromhex(color[1:]), bytes.fromhex(surface[1:])
        edge = bytes.fromhex(outline[1:]) if outline else None

        def blend(front, back, alpha):
            alpha = max(0, min(1, alpha))
            return bytes(round(a * alpha + b * (1 - alpha)) for a, b in zip(front, back))

        pixels = []
        for row in range(size):
            y = max(0, radius - min(row, size - 1 - row))
            line = []
            for column in range(size):
                x = max(0, radius - min(column, size - 1 - column))
                depth = radius + .5 - (x*x + y*y)**.5
                pixel = blend(edge or inside, outside, depth)
                if focused:
                    pixel = blend(outside, pixel, depth - 1.6)
                    pixel = blend(inside, pixel, depth - 3)
                elif edge:
                    pixel = blend(inside, pixel, depth - 1)
                line.append("#" + pixel.hex())
            pixels.append("{" + " ".join(line) + "}")
        image.put(" ".join(pixels))
        return image

    for name, fill, surface, hover, ink, outline in (
        ("TButton", p.stripe, p.background, p.hover, p.text, None),
        ("Accent.TButton", p.accent, p.background, p.accent, p.on_accent, None),
        ("SurfaceAccent.TButton", p.accent, p.surface, p.accent, p.on_accent, None),
        ("Nav.TButton", p.surface, p.sidebar, p.hover, p.text, None),
        ("Current.TButton", p.selected, p.sidebar, p.selected, p.accent, None),
        ("Language.TButton", p.surface, p.sidebar, p.hover, p.text, None),
        ("SelectedLanguage.TButton", p.selected, p.sidebar, p.selected, p.accent, None),
        ("TCombobox", p.surface, p.background, p.surface, p.text, p.border),
        ("TCheckbutton", p.background, p.background, p.background, p.text, None),
        ("Rail.TCheckbutton", p.sidebar, p.sidebar, p.sidebar, p.text, None),
        ("Brand.TFrame", p.stripe, p.sidebar, p.stripe, p.text, p.border),
        ("Metric.TFrame", p.surface, p.background, p.surface, p.text, None),
        ("Well.TFrame", p.surface, p.background, p.surface, p.text, None),
    ):
        element = name + ".round"
        normal = tile(name, fill, surface, outline)
        states = []
        if not name.endswith("Frame"):
            disabled = tile(name + ".disabled", surface, surface)
            focus_color = p.text if fill == p.accent else p.accent
            focus = tile(name + ".focus", fill, surface, focus_color, focused=name != "TCombobox")
            active = tile(name + ".active", hover, surface, outline)
            focus_state = ("focus",) if name == "TCombobox" else ("focus", "user1")
            states = [("disabled", disabled), (*focus_state, focus), ("active", active)]
        if element not in s.element_names():
            s.element_create(element, "image", normal, *states,
                             border=9, padding=0, width=18, height=18, sticky="nsew")
            layout = {"sticky": "nswe"}
            if name.endswith("Button"):
                label = ("Button.label", {"sticky": "nswe"})
                layout["children"] = [("Button.padding", {"sticky": "nswe", "children": [label]})]
            elif name.endswith("Frame"):
                layout["children"] = [("Frame.padding", {"sticky": "nswe"})]
            s.layout(name, [(element, layout)])
        s.configure(name, background=fill, foreground=ink)


class ThemedCombobox(ttk.Combobox):
    """Keep Tk's mouse and keyboard handling and theme the popup when it opens."""

    def __init__(self, master, app, **options):
        self.app = app
        super().__init__(master, postcommand=self.style_popup, **options)

    def style_popup(self):
        palette = self.app.colors
        popup = self.tk.call("ttk::combobox::PopdownWindow", self._w)
        self.tk.call(popup, "configure", "-background", palette.border, "-borderwidth", 0)
        self.tk.call(popup + ".f", "configure", "-padding", (self.app.px(6), self.app.px(4)))
        self.tk.call("grid", "configure", popup + ".f", "-padx", 1, "-pady", 1)
        self.tk.call(popup + ".f.l", "configure",
                     "-background", palette.surface, "-foreground", palette.text,
                     "-selectbackground", palette.selected, "-selectforeground", palette.text,
                     "-font", str(self.app.fonts["body"]), "-relief", "flat",
                     "-borderwidth", 0, "-highlightthickness", 0, "-selectborderwidth", 0)


def combobox_style(root):
    style = root.style
    name = "Choice.downarrow"
    width, height = root.px(29), root.px(20)
    if name not in root.tiles:
        root.tiles[name] = tk.PhotoImage(master=root, width=width, height=height)
    arrow = root.tiles[name]
    step = max(1, root.px(1))
    center = width // 2 - step
    baseline = height // 2 - 2 * step
    for i in range(-4, 5):
        x, y = center + i * step, baseline + (4 - abs(i)) * step
        arrow.put(root.colors.muted, to=(x, y, x + step, y + step * 2))
    if name not in style.element_names():
        style.element_create(name, "image", arrow, sticky="")
    style.layout("TCombobox", [("TCombobox.round", {"sticky": "nswe", "children": [
        (name, {"side": "right"}),
        ("Combobox.padding", {"sticky": "nswe", "children": [("Combobox.textarea", {"sticky": "nswe"})]}),
    ]})])


def checkbox_style(root):
    p, style = root.colors, root.style
    width, height, gap = root.px(32), root.px(18), root.px(7)
    radius = height / 2

    def blend(front, back, alpha):
        weight = min(1, max(0, alpha))
        return bytes(round(a * weight + b * (1 - weight)) for a, b in zip(front, back))

    for selected in (False, True):
        for on_rail in (False, True):
            name = f"Check.{on_rail}.{selected}"
            if name not in root.tiles:
                root.tiles[name] = tk.PhotoImage(master=root, width=width + gap, height=height)
            image = root.tiles[name]
            surface = p.sidebar if on_rail else p.background
            exterior = bytes.fromhex(surface[1:])
            fill = bytes.fromhex((p.accent if selected else p.border)[1:])
            knob = bytes.fromhex((p.on_accent if selected else p.muted)[1:])
            knob_center = width - radius if selected else radius
            rows = []
            for row in range(height):
                pixels = []
                for col in range(width):
                    x, y = col + .5, row + .5
                    dx = max(radius - x, x - (width - radius), 0)
                    distance = (dx * dx + (y - radius)**2)**.5
                    pixel = blend(fill, exterior, radius - distance + .35)
                    knob_distance = ((x - knob_center)**2 + (y - radius)**2)**.5
                    pixel = blend(knob, pixel, radius - root.px(3) - knob_distance + .35)
                    pixels.append("#" + pixel.hex())
                rows.append("{" + " ".join(pixels + [surface] * gap) + "}")
            image.put(" ".join(rows))

    for name, on_rail in (("TCheckbutton", False), ("Rail.TCheckbutton", True)):
        element = name + ".box"
        if element not in style.element_names():
            style.element_create(element, "image", root.tiles[f"Check.{on_rail}.False"],
                                 ("selected", root.tiles[f"Check.{on_rail}.True"]), sticky="w")
            style.layout(name, [(name + ".round", {"sticky": "nswe", "children": [
                ("Checkbutton.padding", {"sticky": "nswe", "children": [
                    (element, {"side": "left"}),
                    ("Checkbutton.label", {"sticky": "nswe", "side": "left"}),
                ]}),
            ]})])


# Each glyph cell is drawn at an integer scale. The silhouettes use stepped
# corners and square marks so they stay consistent at fractional DPI.
_BRAND_PIXELS = (
    "..oooooooooo..",
    ".oooooooooooo.",
    "oooooooooooooo",
    "oooooooo###ooo",
    "ooooooo####ooo",
    "oooooo##oooooo",
    "ooo####ooooooo",
    "ooo####ooooooo",
    "ooo####ooooooo",
    "oooooo##oooooo",
    "ooooooo####ooo",
    "oooooooo###ooo",
    ".oooooooooooo.",
    "..oooooooooo..",
)
_IMPORT_PIXELS = (
    "..oooooooooooo..",
    ".oooooooooooooo.",
    "oooooooooooooooo",
    "oooo######oooooo",
    "oooo#oooo##ooooo",
    "oooo#oooo#o#oooo",
    "oooo#oooo###oooo",
    "oooo#oooooo#oooo",
    "oooo#o####oooooo",
    "oooo#ooooooo#ooo",
    "oooo#o##oooo#ooo",
    "oooo#ooooo#####o",
    "oooo#####ooo#ooo",
    "oooooooooooo#ooo",
    ".oooooooooooooo.",
    "..oooooooooooo..",
)


def draw_brand_icon(canvas, palette, size):
    draw_pixels(canvas, size, _BRAND_PIXELS, palette.stripe, palette.selected, palette.accent)


def draw_import_icon(canvas, palette, size):
    draw_pixels(canvas, size, _IMPORT_PIXELS, palette.surface, palette.selected, palette.accent)


def draw_pixels(canvas, size, pattern, background, tile, ink):
    canvas.configure(background=background)
    canvas.delete("all")
    scale = max(1, size // len(pattern))
    offset = (size - scale * len(pattern)) // 2
    colors = {"o": tile, "#": ink}
    for y, row in enumerate(pattern):
        for x, pixel in enumerate(row):
            if pixel in colors:
                left, top = offset + x * scale, offset + y * scale
                canvas.create_rectangle(left, top, left + scale, top + scale,
                                        fill=colors[pixel], width=0)
