"""Fakturama vocabulary on top of the generic session: toolbar, editors, lists."""
from __future__ import annotations

import time
from collections.abc import Callable

from ..errors import ControlNotFound, ManualReview
from ..ui import grounding as g
from ..ui import node as n
from ..ui.grid import Grid, Row
from ..ui.node import Node, Rect
from ..ui.session import Session


ERROR_VIEW = "Error"
# Windows names a toolbar button by its tooltip, Linux by its caption.
ORDER_BUTTON = ("Order", "Create: New Order")
INVOICE_BUTTON = ("Invoice", "Create: New Invoice")
SAVE_BUTTON = ("Save", "Save the current contents")


def clean(title: str) -> str:
    """Tab titles carry a leading '*' while the editor has unsaved changes."""
    return title.lstrip("*").strip()


class Fakturama:
    def __init__(self, session: Session):
        self.s = session
        self._old_errors = self.error_view()

    # ---- window furniture ----------------------------------------------------
    def folders(self) -> list[Node]:
        """Outermost tab folders: the editor stack and the list stack."""
        return [f for f in self._all_folders() if not self._is_error_view(f)]

    def _all_folders(self) -> list[Node]:
        def outermost(node: Node):
            for child in node.children:
                if child.role == n.TABLIST:
                    yield child
                else:
                    yield from outermost(child)
        return list(outermost(self.s.main()))

    @staticmethod
    def _is_error_view(folder: Node) -> bool:
        return [t.name for t in folder.children if t.role == n.TAB] == [ERROR_VIEW]

    def error_view(self) -> str:
        """Fakturama reports internal errors in a panel below the navigation."""
        return "\n".join(t.value for f in self._all_folders() if self._is_error_view(f)
                         for t in g.find_all(f, n.TEXT))

    def toolbar_button(self, name: tuple[str, ...]) -> Node:
        """A main toolbar button: above every tab folder, unlike the follow-up
        buttons inside an editor that carry the same names."""
        limit = min((f.rect.top for f in self.folders()), default=10**6)
        return g.one([b for b in g.find_all(self.s.main(), n.BUTTON, name)
                      if b.rect.bottom <= limit], f"toolbar button {name[0]!r}")

    def navigate(self, entry: str) -> None:
        self.s.click(self.s.reveal(lambda: g.find(self.s.main(), n.LABEL, entry, self._nav_area())))

    def _nav_area(self) -> Rect:
        main = self.s.main().rect
        left = min(f.rect.left for f in self.folders())
        return Rect(main.left, main.top, left, main.bottom)

    def menu(self, title: str, entry: str) -> None:
        s = self.s
        s.click(g.find(s.main(), n.MENU, title))
        s.click(s.wait(lambda: g.one(
            # An open menu may be reported both on its own and below the menu bar.
            list({x.rect: x for w in s.provider.windows()
                  for x in g.find_all(w, (n.MENU, n.LISTITEM), entry)}.values()),
            f"menu entry {entry!r}"), f"menu {title!r}"))

    def tab_titles(self) -> list[str]:
        return [t.name for f in self.folders() for t in f.children if t.role == n.TAB]

    def no_surprises(self, expected: str = "") -> None:
        """An unexpected dialog or a new entry in the error panel stops the run."""
        errors = self.error_view()
        if errors != self._old_errors:
            raise ManualReview(f"Fakturama reports an error: {errors.strip()[:300]}")
        titles = [t for t in self.s.dialog_titles() if t != expected]
        if titles:
            raise ManualReview(f"Unexpected dialog: {titles}")

    # ---- editors ---------------------------------------------------------------
    def open_editor(self, trigger: Callable[[], None], *titles: str) -> "Editor":
        """Open an editor and wait for its tab. `titles`: accepted spellings."""
        def opened() -> list[str]:
            return [t for t in map(clean, self.tab_titles()) if t in titles]

        if opened():
            raise ManualReview(f"{opened()} is already open with somebody else's data")
        trigger()
        editor = Editor(self, self.s.wait(opened, f"editor {titles}")[0])
        self.no_surprises()
        return editor

    def open_list(self, entry: str, columns: tuple[str, ...]) -> "ListView":
        self.navigate(entry)
        view = ListView(self, entry, columns)
        self.s.wait(view.search_field, f"list {entry!r}")
        return view


class Panel:
    """A tab (editor or list) and everything on its page."""

    def __init__(self, app: Fakturama, title: str):
        self.app, self.s, self.title = app, app.s, title

    def _locate(self) -> tuple[Node, Node]:
        for folder in self.app.folders():
            for child in folder.children:
                if child.role == n.TAB and clean(child.name) == self.title:
                    return child, folder
        raise ControlNotFound(f"Tab {self.title!r} is not open")

    def tab(self) -> Node:
        return self._locate()[0]

    def area(self) -> Rect:
        return self._locate()[1].rect

    def activate(self) -> None:
        if not self.tab().checked:
            self.s.click(self.tab())
            self.s.wait(lambda: self.tab().checked, f"tab {self.title!r} in front")


class Editor(Panel):
    def field(self, label: str | tuple[str, ...], nth: int = 0, roles: tuple[str, ...] = g.FIELDS,
              within: Callable[[], Rect] | None = None) -> Callable[[], Node]:
        """A locator: it re-finds the control each time, so it never goes stale."""
        return lambda: g.field_right_of(self.page(), label, within and within(), nth, roles)

    def page(self) -> Node:
        """This editor's part of the tree (only the active editor has a page)."""
        tab, folder = self._locate()
        if not tab.checked:
            raise ControlNotFound(f"Editor {self.title!r} is not in front")
        return folder

    def inner_tab(self, name: str) -> Node:
        """A tab inside this editor's page (not one of the editor tabs)."""
        top = self._locate()[1]
        return g.one([t for t in g.find_all(top, n.TAB, name) if t.parent is not top],
                     f"inner tab {name!r}")

    def open_inner_tab(self, name: str) -> Callable[[], Rect]:
        """Switch to an inner tab and return its folder as a search area."""
        self.s.wait(lambda: self.inner_tab(name), f"tab {name!r}")
        self.s.click(self.s.reveal(lambda: self.inner_tab(name)))
        time.sleep(0.3)
        return lambda: self.inner_tab(name).parent.rect

    def is_dirty(self) -> bool:
        return self.tab().name.startswith("*")

    def save(self) -> None:
        """Click the toolbar Save once and wait for the tab to lose its '*'.

        Saving renames the tab ('New Order' becomes 'PO000001').
        """
        if not self.is_dirty():
            raise ManualReview(f"{self.title!r} has no unsaved changes to save")
        self.activate()
        before = [clean(t) for t in self.app.tab_titles()]
        position = before.index(self.title)
        self.s.click(self.app.toolbar_button(SAVE_BUTTON))

        def saved() -> str | None:
            self.app.no_surprises()
            titles = self.app.tab_titles()
            if len(titles) != len(before) or titles[position].startswith("*"):
                return None
            return titles[position]

        self.title = self.s.wait(saved, f"{self.title!r} to be saved")

    def close(self) -> None:
        """Close a saved editor so that tabs never pile up and get hidden."""
        if self.is_dirty():
            raise ManualReview(f"{self.title!r} still has unsaved changes")
        self.activate()
        # Not Ctrl+W: a focused date widget swallows it.
        self.app.menu("File", "Close")
        self.s.wait(lambda: self.title not in map(clean, self.app.tab_titles()),
                    f"{self.title!r} to close")


class ListView(Panel):
    def __init__(self, app: Fakturama, title: str, columns: tuple[str, ...]):
        super().__init__(app, title)
        self.grid = Grid(self.s, lambda: g.canvas(self.s.main(), self.area()).visible_rect, columns)

    def search_field(self) -> Node:
        return g.field_right_of(self.s.main(), "Search:", self.area(), roles=(n.TEXT,))

    def categories(self, name: str) -> list[Node]:
        return g.find_all(self._locate()[1], n.TREEITEM, name)

    def search(self, text: str, category: str = "all") -> list[Row]:
        """Search within an explicit category.

        The category tree at the left is a second filter, and Fakturama changes
        it by itself (Documents starts with 'Invoices/unpaid'). Relying on it
        would hide existing records and lead to duplicates. The tree, or a
        branch such as 'Orders', is missing as long as it would be empty.
        """
        if self.categories(category):
            self.s.click(self.s.reveal(lambda: g.one(self.categories(category), f"category {category!r}")))
        elif category != "all":
            return []
        self.s.set_text(self.search_field, text, tab=False)
        rows = self.grid.stable_rows()
        self.app.no_surprises()
        return rows

    def add(self) -> None:
        """The green + at the upper right of the list. Its tooltip starts with
        'Create' in every list; the icon next to it is the red delete button."""
        self.s.click(g.one(
            [b for b in g.find_all(self.s.main(), n.BUTTON, within=self.area())
             if b.hint.startswith("Create") or b.name.startswith("Create")], "green + button"))


class SelectorDialog:
    """'Select the address' / 'Select a product': the Order's existence checks."""

    def __init__(self, app: Fakturama, title: str, columns: tuple[str, ...]):
        self.app, self.s, self.title = app, app.s, title
        self.grid = Grid(self.s, lambda: g.canvas(self.window(), self.window().rect).visible_rect,
                         columns)

    def window(self) -> Node:
        return self.s.dialog(self.title)

    def open(self, icon: Callable[[], Node]) -> "SelectorDialog":
        self.s.click(self.s.reveal(icon))
        self.s.wait(self.window, f"dialog {self.title!r}")
        return self

    def search(self, text: str) -> list[Row] | None:
        """Matching rows, or None if Fakturama already took the only match.

        By default the product dialog accepts an entry by itself as soon as the
        filter leaves exactly one. Typing 'MAT-DESK-02' key by key could thus add
        any product containing an 'M', so the text goes in as one single change.
        """
        self.s.paste_text(
            lambda: g.field_right_of(self.window(), "Search:", roles=(n.TEXT,)), text)
        time.sleep(1.0)  # filter delay plus the dialog's own close event
        if self.title not in self.s.dialog_titles():
            return None
        rows = self.grid.stable_rows()
        self.app.no_surprises(expected=self.title)
        return rows

    def close(self, button: str) -> None:
        self.s.click(g.find(self.window(), n.BUTTON, button))
        self.s.wait_dialog_closed(self.title)
