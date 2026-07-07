# Monitor Dimmer

A lightweight Windows utility that dims all monitors except the ones you want to keep bright — ideal for watching videos or movies without distraction.

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)

## Features

- Detects all connected monitors automatically via the Windows API
- Shows the Remote Desktop `selectedmonitors` ID reported by `mstsc.exe /l`
- Shows temporary RDP ID overlays on each monitor while settings are open
- Select one or multiple monitors to keep bright using checkboxes
- Instantly applies changes — no need to toggle off and on
- Fully black overlay supported (alpha 100%)
- Click-through overlays — apps behind the dim remain usable
- System tray icon with moon/sun indicator
- Double-click tray icon to quickly toggle
- `Ctrl+C` in the terminal exits cleanly

## Requirements

- Python 3.9+
- [pystray](https://pypi.org/project/pystray/)
- [Pillow](https://pypi.org/project/Pillow/)

```
pip install pystray pillow
```

## Usage

```
python monitor-dimmer.py
```

The settings window opens on startup. Select which monitors should stay bright, adjust the dimming level, and click **Abdunkeln**. The monitor labels use the same IDs that Remote Desktop reports through `mstsc.exe /l` and expects in `selectedmonitors:s:...`. The app minimizes to the system tray.

| Action | Effect |
|---|---|
| Checkbox | Toggle dim per monitor (applies immediately) |
| Slider | Adjust darkness (10 % – 100 %) |
| Tray double-click | Toggle all overlays on/off |
| Tray right-click | Menu: toggle · settings · exit |
| `ESC` in settings | Remove all overlays |
| `Ctrl+C` in terminal | Exit cleanly |

## How it works

`EnumDisplayMonitors` (Windows API via `ctypes`) enumerates all connected monitors at startup. For each monitor that should be dimmed, a borderless, always-on-top, semi-transparent black window is placed over it. The `WS_EX_TRANSPARENT` extended window style makes the overlay pass mouse clicks through to the application underneath.

## License

MIT
