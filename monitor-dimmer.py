#!/usr/bin/env python3
"""
Monitor Dimmer mit Tray-Icon
Abhaengigkeiten: pip install pystray pillow
"""

import tkinter as tk
from tkinter import ttk
import ctypes
from ctypes import wintypes
import signal
try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    import sys, textwrap
    print(textwrap.dedent("""\
        Fehlende Pakete. Bitte installieren mit:
          pip install pystray pillow
    """))
    sys.exit(1)

GWL_EXSTYLE       = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE  = 0x08000000
DISPLAY_DEVICE_ACTIVE = 0x00000001
ENUM_CURRENT_SETTINGS = -1

user32 = ctypes.windll.user32


def enable_dpi_awareness():
    """Use physical pixels for monitor coordinates and overlay placement."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


enable_dpi_awareness()


# ---------------------------------------------------------------------------
# Monitor-Erkennung
# ---------------------------------------------------------------------------

class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb",           wintypes.DWORD),
        ("DeviceName",   wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags",   wintypes.DWORD),
        ("DeviceID",     wintypes.WCHAR * 128),
        ("DeviceKey",    wintypes.WCHAR * 128),
    ]


class POINTL(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName",       wintypes.WCHAR * 32),
        ("dmSpecVersion",      wintypes.WORD),
        ("dmDriverVersion",    wintypes.WORD),
        ("dmSize",             wintypes.WORD),
        ("dmDriverExtra",      wintypes.WORD),
        ("dmFields",           wintypes.DWORD),
        ("dmPosition",         POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor",            wintypes.SHORT),
        ("dmDuplex",           wintypes.SHORT),
        ("dmYResolution",      wintypes.SHORT),
        ("dmTTOption",         wintypes.SHORT),
        ("dmCollate",          wintypes.SHORT),
        ("dmFormName",         wintypes.WCHAR * 32),
        ("dmLogPixels",        wintypes.WORD),
        ("dmBitsPerPel",       wintypes.DWORD),
        ("dmPelsWidth",        wintypes.DWORD),
        ("dmPelsHeight",       wintypes.DWORD),
        ("dmDisplayFlags",     wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod",        wintypes.DWORD),
        ("dmICMIntent",        wintypes.DWORD),
        ("dmMediaType",        wintypes.DWORD),
        ("dmDitherType",       wintypes.DWORD),
        ("dmReserved1",        wintypes.DWORD),
        ("dmReserved2",        wintypes.DWORD),
        ("dmPanningWidth",     wintypes.DWORD),
        ("dmPanningHeight",    wintypes.DWORD),
    ]


def get_rdp_monitors():
    """Read the same monitor IDs that mstsc.exe /l shows."""
    monitors = []
    device_index = 0

    while True:
        device = DISPLAY_DEVICEW()
        device.cb = ctypes.sizeof(DISPLAY_DEVICEW)

        if not user32.EnumDisplayDevicesW(None, device_index, ctypes.byref(device), 0):
            break

        if device.StateFlags & DISPLAY_DEVICE_ACTIVE:
            mode = DEVMODEW()
            mode.dmSize = ctypes.sizeof(DEVMODEW)

            if user32.EnumDisplaySettingsW(device.DeviceName, ENUM_CURRENT_SETTINGS, ctypes.byref(mode)):
                monitors.append(dict(
                    rdp_id = device_index,
                    width  = mode.dmPelsWidth,
                    height = mode.dmPelsHeight,
                    x      = mode.dmPosition.x,
                    y      = mode.dmPosition.y,
                ))

        device_index += 1

    return monitors


def apply_rdp_monitor_ids(monitors):
    rdp_monitors = get_rdp_monitors()

    if not rdp_monitors:
        for monitor in monitors:
            monitor["rdp_id"] = monitor["index"] - 1
        return

    unmatched = rdp_monitors[:]
    for monitor in monitors:
        match = next((
            rdp for rdp in unmatched
            if (
                rdp["x"] == monitor["x"]
                and rdp["y"] == monitor["y"]
                and rdp["width"] == monitor["width"]
                and rdp["height"] == monitor["height"]
            )
        ), None)

        if match is None:
            monitor["rdp_id"] = monitor["index"] - 1
            continue

        monitor["rdp_id"] = match["rdp_id"]
        unmatched.remove(match)


def get_monitors():
    monitors = []

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize",    ctypes.c_ulong),
            ("rcMonitor", wintypes.RECT),
            ("rcWork",    wintypes.RECT),
            ("dwFlags",   ctypes.c_ulong),
        ]

    MonitorEnumProc = ctypes.WINFUNCTYPE(
        ctypes.c_bool, ctypes.c_ulong, ctypes.c_ulong,
        ctypes.POINTER(wintypes.RECT), ctypes.c_long,
    )

    def _cb(hMon, _hDC, _lpRect, _data):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hMon, ctypes.byref(mi))
        r = mi.rcMonitor
        monitors.append(dict(
            index   = len(monitors) + 1,
            x       = r.left,
            y       = r.top,
            width   = r.right  - r.left,
            height  = r.bottom - r.top,
            primary = bool(mi.dwFlags & 1),
        ))
        return True

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(_cb), 0)
    apply_rdp_monitor_ids(monitors)
    monitors.sort(key=lambda m: m["rdp_id"])
    return monitors


# ---------------------------------------------------------------------------
# Tray-Icon
# ---------------------------------------------------------------------------

def make_icon(dimmed: bool) -> Image.Image:
    """Erstellt ein 64x64 Tray-Icon: Mond (an) oder Sonne (aus)."""
    img  = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Monitor-Rahmen
    outline = (100, 130, 255) if dimmed else (160, 160, 160)
    fill    = (20, 20, 60)    if dimmed else (50, 50, 55)
    draw.rounded_rectangle([4, 6, 60, 50], radius=5, fill=fill, outline=outline, width=2)
    draw.rectangle([28, 50, 36, 57], fill=outline)
    draw.rectangle([18, 56, 46, 60], fill=outline)

    if dimmed:
        # Mond (Sichel) - hell auf dunklem Grund, gut sichtbar im Tray
        draw.ellipse([14, 14, 50, 50], fill=(255, 255, 255))
        draw.ellipse([24, 10, 60, 46], fill=(20, 20, 60))
    else:
        # Sonne
        cx, cy, r = 32, 28, 11
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 215, 0))
        for i in range(8):
            import math
            angle = math.radians(i * 45)
            x1 = cx + (r + 3) * math.cos(angle)
            y1 = cy + (r + 3) * math.sin(angle)
            x2 = cx + (r + 7) * math.cos(angle)
            y2 = cy + (r + 7) * math.sin(angle)
            draw.line([x1, y1, x2, y2], fill=(255, 215, 0), width=2)

    return img


# ---------------------------------------------------------------------------
# Overlay-Fenster
# ---------------------------------------------------------------------------

class Overlay:
    _counter = 0

    def __init__(self, root, monitor, alpha):
        Overlay._counter += 1
        title = f"__DimOverlay_{Overlay._counter}__"

        w = tk.Toplevel(root)
        w.title(title)
        w.configure(bg="black")
        w.geometry(
            f"{monitor['width']}x{monitor['height']}"
            f"+{monitor['x']}+{monitor['y']}"
        )
        w.attributes("-alpha", alpha)   # setzt intern WS_EX_LAYERED
        w.attributes("-topmost", True)
        w.update()

        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)

        w.overrideredirect(True)
        self._w = w

    def destroy(self):
        try:
            self._w.destroy()
        except tk.TclError:
            pass


class IdOverlay:
    _counter = 0

    def __init__(self, root, monitor):
        IdOverlay._counter += 1
        title = f"__MonitorIdOverlay_{IdOverlay._counter}__"
        width = 190
        height = 86
        x = monitor["x"] + (monitor["width"] - width) // 2
        y = monitor["y"] + max(32, monitor["height"] // 10)

        w = tk.Toplevel(root)
        w.title(title)
        w.configure(bg="#101820")
        w.geometry(f"{width}x{height}+{x}+{y}")
        w.attributes("-alpha", 0.92)
        w.attributes("-topmost", True)
        w.overrideredirect(True)

        frame = tk.Frame(w, bg="#101820", highlightbackground="#5cc8ff", highlightthickness=2)
        frame.pack(fill="both", expand=True)
        tk.Label(
            frame, text="RDP ID", bg="#101820", fg="#b6c7d6",
            font=("Segoe UI", 10, "bold")
        ).pack(pady=(10, 0))
        tk.Label(
            frame, text=str(monitor["rdp_id"]), bg="#101820", fg="white",
            font=("Segoe UI", 28, "bold")
        ).pack()

        w.update()
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)

        self._w = w

    def lift(self):
        try:
            self._w.lift()
            self._w.attributes("-topmost", True)
        except tk.TclError:
            pass

    def destroy(self):
        try:
            self._w.destroy()
        except tk.TclError:
            pass


# ---------------------------------------------------------------------------
# Haupt-App
# ---------------------------------------------------------------------------

class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()            # Kein Hauptfenster sichtbar

        self.monitors  = get_monitors()
        self.overlays: dict[int, Overlay] = {}   # monitor-index -> Overlay
        self.id_overlays: dict[int, IdOverlay] = {}
        self._tray     = None
        self._settings = None

        # Primaeren Monitor vorausgewaehlt (hell), alle anderen abgedunkelt
        self.keep = {
            m["index"]: tk.BooleanVar(value=m["primary"])
            for m in self.monitors
        }
        for var in self.keep.values():
            var.trace_add("write", lambda *_: self.dim() if self.overlays else None)
        self.alpha = tk.DoubleVar(value=1.0)

    # ------------------------------------------------------------------ Overlays

    def dim(self):
        alpha      = self.alpha.get()
        should_dim = {m["index"] for m in self.monitors if not self.keep[m["index"]].get()}

        # Overlays entfernen, die jetzt hell sein sollen
        for idx in list(self.overlays):
            if idx not in should_dim:
                self.overlays.pop(idx).destroy()

        # Overlays hinzufuegen, die noch fehlen
        for m in self.monitors:
            if m["index"] in should_dim and m["index"] not in self.overlays:
                self.overlays[m["index"]] = Overlay(self.root, m, alpha)

        self._refresh()

    def undim(self):
        for o in self.overlays.values():
            o.destroy()
        self.overlays.clear()
        self._refresh()

    def toggle(self):
        self.undim() if self.overlays else self.dim()

    def _refresh(self):
        """Tray-Icon und Einstellungsbutton synchronisieren."""
        active = bool(self.overlays)
        if self._tray:
            self._tray.icon  = make_icon(active)
            self._tray.title = "Monitor Dimmer  [AN]" if active else "Monitor Dimmer  [AUS]"
        if self._settings and self._settings.winfo_exists():
            try:
                self._btn.configure(text="Aufhellen   (ESC)" if active else "Abdunkeln")
            except tk.TclError:
                pass
        self._raise_id_overlays()

    def _show_id_overlays(self):
        for m in self.monitors:
            if m["index"] not in self.id_overlays:
                self.id_overlays[m["index"]] = IdOverlay(self.root, m)
        self._raise_id_overlays()

    def _raise_id_overlays(self):
        for overlay in self.id_overlays.values():
            overlay.lift()

    def _hide_id_overlays(self):
        for overlay in self.id_overlays.values():
            overlay.destroy()
        self.id_overlays.clear()

    # ------------------------------------------------------------------ Tray

    def _build_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem(
                "Abdunkeln / Aufhellen",
                lambda _icon, _item: self.root.after(0, self.toggle),
                default=True,
            ),
            pystray.MenuItem(
                "Einstellungen ...",
                lambda _icon, _item: self.root.after(0, self._show_settings),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Beenden",
                lambda _icon, _item: self.root.after(0, self._quit),
            ),
        )
        self._tray = pystray.Icon(
            name  = "monitor_dimmer",
            icon  = make_icon(False),
            title = "Monitor Dimmer  [AUS]",
            menu  = menu,
        )

    # ------------------------------------------------------------------ Einstellungen

    def _show_settings(self):
        if self._settings is None or not self._settings.winfo_exists():
            self._build_settings()
        self._settings.deiconify()
        self._settings.lift()
        self._settings.focus_force()
        self._show_id_overlays()

    def _hide_settings(self):
        self._hide_id_overlays()
        if self._settings and self._settings.winfo_exists():
            self._settings.withdraw()

    def _build_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Monitor Dimmer - Einstellungen")
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self._hide_settings)
        win.bind("<Unmap>", lambda e: self._hide_id_overlays() if e.widget is win else None)
        win.bind("<Map>", lambda e: self._show_id_overlays() if e.widget is win else None)
        self._settings = win

        f = ttk.Frame(win, padding=16)
        f.grid()

        ttk.Label(
            f, text="Hell lassen (nicht abdunkeln):",
            font=("Segoe UI", 10, "bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        for row, m in enumerate(self.monitors, start=1):
            label = (
                f"selectedmonitors ID {m['rdp_id']}   "
                f"{m['width']} x {m['height']}   ({m['x']}, {m['y']})"
            )
            if m["primary"]:
                label += "   (Primär)"
            ttk.Checkbutton(
                f, text=label,
                variable=self.keep[m["index"]]
            ).grid(row=row, column=0, columnspan=2, sticky="w", pady=2)

        sep = len(self.monitors) + 2
        ttk.Separator(f, orient="horizontal").grid(
            row=sep, column=0, columnspan=2, sticky="ew", pady=10
        )
        ttk.Label(f, text="Abdunkelung:").grid(row=sep + 1, column=0, sticky="w")
        ttk.Scale(
            f, from_=0.10, to=1.0,
            variable=self.alpha, orient="horizontal", length=200
        ).grid(row=sep + 1, column=1, padx=(10, 0))

        self._btn = ttk.Button(f, text="Abdunkeln", command=self._toggle_from_settings, width=22)
        self._btn.grid(row=sep + 2, column=0, columnspan=2, pady=(14, 0))

        ttk.Label(
            f, text="Doppelklick auf Tray-Icon = Schnellumschaltung",
            foreground="gray", font=("Segoe UI", 8)
        ).grid(row=sep + 3, column=0, columnspan=2, pady=(6, 0))

        win.bind("<Escape>", lambda _e: self.root.after(0, self.undim))
        self._refresh()

    def _toggle_from_settings(self):
        self.toggle()

    # ------------------------------------------------------------------ Quit

    def _quit(self):
        self._hide_id_overlays()
        self.undim()
        if self._tray:
            self._tray.stop()
        self.root.destroy()

    # ------------------------------------------------------------------ Run

    def run(self):
        signal.signal(signal.SIGINT, lambda *_: self.root.after(0, self._quit))
        # Tkinter blockiert Signal-Verarbeitung - kurzer Polling-Tick genuegt
        def _poll():
            self.root.after(200, _poll)
        _poll()

        self._build_tray()
        try:
            self._tray.run_detached()   # interner Thread, blockiert nicht
        except Exception as e:
            print(f"Tray-Icon Fehler: {e}")
        self._show_settings()           # Einstellungen beim Start anzeigen
        self.root.mainloop()


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    App().run()
