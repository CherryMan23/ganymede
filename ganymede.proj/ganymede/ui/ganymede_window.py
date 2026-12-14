# python
import os
import logging
from contextlib import ExitStack
from math       import isfinite
from threading  import Event, Thread
from typing     import TYPE_CHECKING, Optional
# 3rd party
import glfw
import OpenGL.GL as gl
if TYPE_CHECKING:
    from imgui.integrations.glfw import GlfwRenderer
# project
from .i_ganymede_window_draw_processor import IGanymedeWindowDrawProcessor
from .numpy_image_renderer             import NumpyImageRenderer
from .window_context                   import WindowContext
from .window_info                      import WindowInfo


def impl_glfw_init(
    window_name : str,
    width       : int = 1280,
    height      : int = 720
):
    if not glfw.init():
        raise RuntimeError('Could not initialize GLFW.')

    try:
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, gl.GL_TRUE)

        window = glfw.create_window(int(width), int(height), window_name, None, None)
        if not window:
            raise RuntimeError(f'Could not create window {window_name!r}.')

        glfw.make_context_current(window)
        return window
    except BaseException:
        glfw.terminate()
        raise



_IMGUI_FONT_CANDIDATES = [
    'C:/Windows/Fonts/CONSOLA.TTF',
    '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
]
    
_IMGUI_WINDOW_FONT = "C:/Windows/Fonts/CONSOLA.TTF" 

@staticmethod
def __setup_imgui_font():
    global _IMGUI_WINDOW_FONT
    for font_path in _IMGUI_FONT_CANDIDATES:
        if os.path.isfile(font_path):
            _IMGUI_WINDOW_FONT = font_path
            return

    logging.warning('Не найден шрифт с кириллицей для imgui')
    
__setup_imgui_font()



class GanymedeWindow:
    __IMGUI_AUX_LOGGER  = logging.getLogger('ganymede.imgui_auxiliary')
    __IMGUI_WINDOW_FONT = _IMGUI_WINDOW_FONT

    __window_name : str
    __processor   : IGanymedeWindowDrawProcessor
    __stop_flag   : Event
    __thread      : Thread

    impl : Optional['GlfwRenderer']


    def __init__(
        self,
        window_name : str,
        processor   : IGanymedeWindowDrawProcessor
    ):
        self.__window_name = window_name
        self.__processor   = processor
        self.__stop_flag   = Event()
        self.__thread      = Thread(target=self.__process, daemon=True)

        self.backgroundColor = (0.0, 0.0, 0.0, 1.0)
        self.impl            = None


    def __init_imgui(self, resources : ExitStack) -> None:
        import imgui
        from imgui.integrations.glfw import GlfwRenderer

        imgui_context = imgui.create_context()
        resources.callback(imgui.destroy_context, imgui_context)
        io = imgui.get_io()

        ranges = io.fonts.get_glyph_ranges_cyrillic()
        try:
            io.fonts.add_font_from_file_ttf(
                self.__IMGUI_WINDOW_FONT,
                14.0,
                None,
                ranges
            )
        except Exception:
            self.__IMGUI_AUX_LOGGER.warning(
                f'Could not load font {self.__IMGUI_WINDOW_FONT}.'
            )

        self.impl = GlfwRenderer(self.window)
        resources.callback(self.impl.shutdown)


    def __get_info(self) -> WindowInfo:
        width, height = glfw.get_framebuffer_size(self.window)
        pos_x, pos_y  = glfw.get_window_pos(self.window)

        scale = None
        if hasattr(glfw, 'get_window_content_scale'):
            scale_x, _ = glfw.get_window_content_scale(self.window)
            if isfinite(scale_x) and scale_x > 0.0:
                scale = scale_x

        return WindowInfo(width, height, pos_x, pos_y, scale)


    def __draw_frame(self, info : WindowInfo, renderer : NumpyImageRenderer) -> None:
        context = WindowContext(info, renderer)
        gl.glViewport(0, 0, info.width, info.height)
        try:
            context.draw_background_color(*self.backgroundColor)
            self.__processor.draw_process(context)
        finally:
            context._end_draw()

        if self.impl is not None:
            import imgui

            self.impl.process_inputs()
            imgui.new_frame()
            self.__processor.imgui_process(context)
            imgui.render()
            self.impl.render(imgui.get_draw_data())

        glfw.swap_buffers(self.window)


    def __process(self) -> None:
        with ExitStack() as resources:
            resources.callback(self.__stop_flag.set)
            self.window = impl_glfw_init(self.__window_name)
            resources.callback(glfw.terminate)
            resources.callback(glfw.destroy_window, self.window)

            if type(self.__processor).imgui_process is not IGanymedeWindowDrawProcessor.imgui_process:
                self.__init_imgui(resources)

            renderer = NumpyImageRenderer()
            resources.callback(renderer.close)

            while not self.__stop_flag.is_set() and not glfw.window_should_close(self.window):
                glfw.poll_events()
                info = self.__get_info()
                if info.width == 0 or info.height == 0:
                    glfw.wait_events_timeout(0.05)
                    continue

                self.__draw_frame(info, renderer)


    def start(self) -> None:
        self.__thread.start()


    def stop(self) -> None:
        self.__stop_flag.set()


    def join(self) -> None:
        self.__thread.join()


    def is_stopped(self) -> bool:
        return self.__stop_flag.is_set()
