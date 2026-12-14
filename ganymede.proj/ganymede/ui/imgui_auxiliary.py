"""Compatibility imports for processors using the original ImGui-only API."""

# python
from abc import abstractmethod
# project
from .ganymede_window                  import GanymedeWindow, impl_glfw_init
from .i_ganymede_window_draw_processor import IGanymedeWindowDrawProcessor
from .window_context                   import WindowContext
from .window_info                      import WindowInfo


class IImguiProcessor(IGanymedeWindowDrawProcessor):
    @abstractmethod
    def process(self, window_info : WindowInfo) -> None:
        raise NotImplementedError()


    def draw_process(self, context : WindowContext) -> None:
        return None


    def imgui_process(self, context : WindowContext) -> None:
        self.process(context.get_info())


IMGUIWindow = GanymedeWindow
