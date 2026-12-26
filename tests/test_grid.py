"""Reading a table through the clipboard, with a scripted stand-in for the desktop."""
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("botcity.core", reason="the grid uses the session module")

from fakturama_bot.errors import ControlNotFound  # noqa: E402
from fakturama_bot.ui.grid import Grid  # noqa: E402


def grid(answers, monkeypatch):
    """`answers`: what the clipboard holds on each look after Ctrl+C, None = not yet."""
    held, queue = {}, list(answers)

    def get():
        return (queue.pop(0) if queue else None) or held["marker"]

    bot = NS(copy_to_clipboard=lambda text: held.update(marker=text), control_c=lambda: None,
             control_a=lambda: None, get_clipboard=get)
    table = Grid(NS(bot=bot), lambda: None, ("SKU", "Name"))
    monkeypatch.setattr(table, "focus", lambda: None)
    monkeypatch.setattr(table, "_row_pixels", lambda: None)
    monkeypatch.setattr("fakturama_bot.ui.grid.ImageChops.difference",
                        lambda a, b: NS(getbbox=lambda: (0, 0, 1, 1)))  # selecting changed pixels
    return table


def test_slow_clipboard_is_waited_for(monkeypatch):
    assert grid([None, None, "A-1\tnull\nB-2\tLamp"], monkeypatch).rows() == [
        {"SKU": "A-1", "Name": ""}, {"SKU": "B-2", "Name": "Lamp"}]


def test_table_with_content_is_never_reported_as_empty(monkeypatch):
    ticks = iter(range(100))
    monkeypatch.setattr("fakturama_bot.ui.grid.time", NS(monotonic=lambda: next(ticks), sleep=lambda _: None))
    with pytest.raises(ControlNotFound):
        grid([], monkeypatch).rows()
