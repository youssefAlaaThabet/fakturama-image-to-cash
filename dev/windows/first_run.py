"""Confirm Fakturama's first-run dialogs and wait for its main window.

    python dev/windows/first_run.py [file for the raw UIA tree]
"""
import sys
import time
from pathlib import Path

import uiautomation as auto

DIALOGS = ("Information", "Fakturama Initialization")  # innermost first


def walk(control, depth=0):
    yield depth, control
    for child in control.GetChildren():
        yield from walk(child, depth + 1)


def tops():
    return [w for w in auto.GetRootControl().GetChildren() if (w.Name or "").startswith("Fakturama")]


def confirm() -> None:
    windows = [c for top in tops() for _, c in walk(top) if c.ControlTypeName == "WindowControl"]
    for title in DIALOGS:
        for window in windows:
            if window.Name == title:
                ok = [c for d, c in walk(window) if c.ControlTypeName == "ButtonControl" and c.Name == "OK"]
                print("Confirming", title, flush=True)
                window.SetActive()
                ok[-1].Click(simulateMove=False)
                return


for _ in range(100):
    try:
        if any(w.Name.startswith("Fakturama - ") for w in tops()):
            break
        confirm()
    except Exception as exc:  # a window closed while we were reading it
        print(repr(exc), flush=True)
    time.sleep(3)
else:
    sys.exit("Fakturama did not start")
time.sleep(8)

if len(sys.argv) > 1:
    lines = []
    for depth, c in (x for top in tops() for x in walk(top)):
        b = c.BoundingRectangle
        lines.append(f"{'  ' * depth}{c.ControlTypeName} {c.Name!r} class={c.ClassName!r} help={c.HelpText!r} "
                     f"[{b.left},{b.top},{b.right},{b.bottom}]{' offscreen' if c.IsOffscreen else ''}")
    Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[1]).write_text("\n".join(lines), encoding="utf-8")
print("ready")
