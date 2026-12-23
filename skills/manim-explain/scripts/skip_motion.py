"""Skip the in-between poses of tweens nobody will look at.

A ``tween`` rebuilds its object in Python at every frame. A render worker draws only its own
frames, and a plan check samples only windows that changed, but both play the whole film, so
without this they would pay for every pose. ``skip_unseen`` makes a tween jump straight to its
final pose whenever its event is not being looked at; what follows it is unchanged.

Run as a module it is a render worker with that shortcut, for its own frame range::

    python scripts/skip_motion.py <video_dir> <first> <stop> <clip.mp4>
"""

import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import manimgx as m

from explain.actions import Director
from explain.objects import Builder

MARGIN_S = 0.2
FRAME_S = 1 / 30


def skip_unseen(watched: Callable[[Director, float], bool]) -> None:
    """Make every tween of an unwatched event skip its in-between poses.

    Args:
        watched: ``(director, seconds the event may run) -> bool``, asked as an event starts.
    """
    original = Director.do_tween
    full = m.UpdateFromAlphaFunc

    def do_tween(self: Director, a: dict, span: float, limit: float) -> list[m.Animation]:
        """``Director.do_tween``, posing only at the end when nobody is watching.

        Args:
            self: The director.
            a: The action.
            span: Phrase length (s).
            limit: Seconds available.

        Returns:
            The animations.
        """
        seen = watched(self, limit)
        # a play rounds up to whole frames; ending a frame early keeps back-to-back tweens on the voice
        limit = max(limit - FRAME_S, FRAME_S)
        if seen:
            return original(self, a, span, limit)

        def jump(mob: m.Mobject, pose: Callable, **options: object) -> m.Animation:
            """An animation that calls the pose only once it has reached its end.

            Args:
                mob: The object.
                pose: ``(mobject, eased progress)``.
                **options: Animation options.

            Returns:
                The animation.
            """
            return full(mob, lambda mobject, t: pose(mobject, t) if t >= 1 else None, **options)

        m.UpdateFromAlphaFunc = jump
        try:
            return original(self, a, span, limit)
        finally:
            m.UpdateFromAlphaFunc = full

    Director.do_tween = do_tween



def never_empty() -> None:
    """Give a component that draws nothing an invisible speck.

    manimgx leaves a mobject without any drawn part out of the scene, so a shape that starts
    empty would stay missing for the whole tween that brings it in.
    """
    original = Builder.component

    def component(self: Builder, spec: dict) -> m.Mobject:
        """``Builder.component``, never without a drawn part.

        Args:
            self: The builder.
            spec: The layout entry.

        Returns:
            The component's mobject.
        """
        mob = original(self, spec)
        if mob.family_members_with_points():
            return mob
        centre = self.kit.pt(self.kit.style.canvas.width / 2, self.kit.style.canvas.height / 2)
        return m.VGroup(m.Circle(radius=0.01, color=m.BLACK, fill_opacity=0.004, stroke_width=0).move_to(centre))

    Builder.component = component


never_empty()


if __name__ == "__main__":
    from part_digests import plan_uses_parts, use_part_digests

    from explain import worker
    from explain.paths import Video
    from explain.styles import load_style

    first, stop = int(sys.argv[2]), int(sys.argv[3])
    fps = load_style(Video.at(sys.argv[1]).style_name).canvas.fps
    lo, hi = first / fps - MARGIN_S, stop / fps + MARGIN_S
    if plan_uses_parts(Video.at(sys.argv[1])):
        use_part_digests()
    skip_unseen(lambda director, limit: director.scene.time < hi and director.scene.time + limit > lo)
    worker.main()
