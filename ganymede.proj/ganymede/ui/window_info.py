# python
from dataclasses import dataclass
from typing      import Optional


@dataclass
class WindowInfo:
    """Framebuffer size in pixels, client origin on screen and GLFW content scale."""

    width  : int
    height : int

    pos_x : int = 0
    pos_y : int = 0

    scale : Optional[float] = None
