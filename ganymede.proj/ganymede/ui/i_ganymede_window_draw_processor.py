# python
from abc import ABC, abstractmethod
# project
from .window_context import WindowContext


class IGanymedeWindowDrawProcessor(ABC):
    @abstractmethod
    def draw_process(self, context : WindowContext) -> None:
        """Draw the background and images before the ImGui widgets are drawn."""
        raise NotImplementedError()


    def imgui_process(self, context : WindowContext) -> None:
        """Override to draw widgets on top of the images using the same frame information."""
        return None
