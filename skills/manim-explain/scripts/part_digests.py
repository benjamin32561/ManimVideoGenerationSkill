"""Finer digests for custom shapes: editing one shape redoes only the parts that show it.

``explain.windows`` ties every window to the whole ``custom.py``, so any edit there makes the
whole film stale. Here a window depends only on the custom code its own objects reach: the
component's function, every function it calls, and the module's constants and imports. When a
component picks others by name at run time (``globals()``, ``getattr``), the names in its layout
entry are followed; if none can be, it depends on the whole file, as before.
"""

import ast
import hashlib
import json
from dataclasses import replace
from pathlib import Path

from explain import scene
from explain.paths import Video
from explain.plan import Event, Layout, code_digest
from explain.styles import Style
from explain.windows import Ledger, fold

SCHEME = 3
DYNAMIC = {"globals", "getattr", "vars", "eval"}


def strings(value: object) -> set[str]:
    """Every string inside a layout entry.

    Args:
        value: Any JSON value.

    Returns:
        The strings, without a ``custom:`` prefix.
    """
    if isinstance(value, str):
        return {value.removeprefix("custom:")}
    children = value.values() if isinstance(value, dict) else value if isinstance(value, (list, tuple)) else ()
    return set().union(*(strings(child) for child in children))


class CustomCode:
    """The functions of one ``custom.py`` and what each of them reaches.

    Args:
        path: The file; it may not exist.
    """

    def __init__(self, path: Path) -> None:
        """Split the file into functions and shared module code.

        Args:
            path: The file; it may not exist.
        """
        self.text = path.read_text() if path.is_file() else ""
        self.source: dict[str, str] = {}
        self.uses: dict[str, set[str]] = {}
        shared = []
        for node in ast.parse(self.text).body:
            code = ast.dump(node)
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                self.source[node.name] = code
                self.uses[node.name] = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            else:
                shared.append(code)
                self.uses.setdefault("", set()).update(n.id for n in ast.walk(node) if isinstance(n, ast.Name))
        self.shared = "\n".join(shared)

    def digest(self, spec: dict) -> str | None:
        """Hash the custom code one object depends on.

        Args:
            spec: The object's layout entry.

        Returns:
            A hex SHA-256, or None for an object without custom code.
        """
        name = str(spec.get("name", ""))
        if not name.startswith("custom:"):
            return None
        named = strings(spec) & self.source.keys()
        reached, pending = set(), list(named | (self.uses.get("", set()) & self.source.keys()))
        while pending:
            function = pending.pop()
            if function not in reached:
                reached.add(function)
                pending += self.uses[function] & self.source.keys()
        dynamic = any(self.uses[f] & DYNAMIC for f in reached)
        root = name.removeprefix("custom:")
        if root not in self.source or (dynamic and named == {root}):
            return hashlib.sha256(self.text.encode()).hexdigest()
        parts = [self.shared, *(self.source[f] for f in sorted(reached))]
        return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def use_part_digests() -> None:
    """Make every scene of this process digest its windows part by part."""

    def base_digest(video: Video, style: Style) -> str:
        """``code_digest`` without the custom file, which the windows now track themselves.

        Args:
            video: The video.
            style: Its style pack.

        Returns:
            A hex SHA-256.
        """
        PartLedger.code = CustomCode(video.custom)

        class WithoutCustom:
            """The video as ``code_digest`` sees it, with no custom file."""

            layout = video.layout
            custom = video.dir / "no-custom.py"

        return hashlib.sha256(f"{SCHEME}{code_digest(WithoutCustom, style)}".encode()).hexdigest()

    scene.code_digest = base_digest
    scene.Ledger = PartLedger


class PartLedger(Ledger):
    """A ledger that ties each window to what is on screen in it, and to nothing else.

    The plain ledger folds every earlier event into one state, so editing an object changes every
    later window, even after the object has left. This one keeps a history per object. A window
    depends on its own event, on the histories of the objects it touches or that are on screen,
    and on their drawing order.
    """

    code: CustomCode

    def __init__(self, layout: Layout, base: str) -> None:
        """Add each custom object's code digest to its spec, and start at the empty canvas.

        Args:
            layout: The layout plan.
            base: The digest of the shared code and style.
        """
        tagged = {oid: {**spec, "~code": self.code.digest(spec)} if spec["type"] == "component" else spec
                  for oid, spec in layout.objects.items()}
        super().__init__(Layout(tagged, layout.groups, layout.paths, layout.parts), base)
        self.base = self.state
        self.history: dict[str, str] = {}
        self.visible: dict[str, None] = {}
        self.moved: dict[str, int] = {}
        self.events = 0

    def window(self, event: Event, start: float, limit: float) -> str:
        """The digest of one event's window; the ledger then moves past the event.

        Args:
            event: The event about to play.
            start: When its play starts (s).
            limit: Seconds its actions may run.

        Returns:
            The window digest.
        """
        touched = self.touched(event)
        shown = list(dict.fromkeys(self.layout.parts.get(leaf, leaf) for leaf in self.visible))
        order = sorted(shown, key=lambda oid: self.moved.get(oid, -1))
        specs = {oid: self.layout.objects[oid] for oid in sorted(touched)}
        states = {oid: self.history.get(oid) for oid in sorted(touched | set(shown))}
        digest = fold(self.base, states, shown, order, sorted(self.visible), self.view(event, lasting=False), specs,
                      event.end - event.start, round(start, 6), round(limit, 6))
        for action in event.actions:
            self.remember(replace(event, actions=(action,)))
        return digest

    def remember(self, event: Event) -> None:
        """Move past one action: its lasting effect joins the history of the objects it acts on.

        Args:
            event: The event, holding only this action.
        """
        action = event.actions[0]
        self.events += 1
        touched = sorted(self.touched(event))
        lasting = self.view(event, lasting=True)
        if lasting:
            past = {oid: self.history.get(oid) for oid in touched}
            specs = {oid: self.layout.objects[oid] for oid in touched}
            for oid in touched:
                self.history[oid] = fold(oid, past, specs, lasting)
                self.moved[oid] = self.events
        kind = action["action"]
        for leaf in self.layout.leaves(action.get("targets", []) + ([action["target"]] if "target" in action else [])):
            if kind == "fade_out":
                self.visible.pop(leaf, None)
            else:
                self.visible.setdefault(leaf)
        if kind == "morph":
            for leaf in self.layout.leaves([action["source"]]):
                self.visible.pop(leaf, None)


def plan_uses_parts(video: Video) -> bool:
    """Whether the last plan check digested its windows part by part.

    Args:
        video: The video.

    Returns:
        True when its report says so.
    """
    return video.plan_report.is_file() and json.loads(video.plan_report.read_text()).get("scheme") == SCHEME
