# python
import os
import sys
import ctypes
import logging
from contextlib import ExitStack
from math       import isfinite
from threading  import Event, Thread
from typing     import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
# 3rd party
from PIL import Image as ImageModule
from PIL.Image import Image
import glfw
import OpenGL.GL as gl
import imgui
if TYPE_CHECKING:
    from imgui.integrations.glfw import GlfwRenderer
# project
import ganymede.math.bbox2 as m_bbox2
from ganymede.math.primitives import Point2i, Size2i

from .i_ganymede_window_draw_processor import IGanymedeWindowDrawProcessor
from .input_event                      import (
    InputActionType, InputEvent, KeyboardEvent, KeyboardKey, MouseButton, MouseEvent, MouseScrollEvent
)
from .numpy_image_renderer             import NumpyImageRenderer
from .window_context                   import WindowContext
from .window_info                      import WindowInfo
from .window_mode                      import WindowMode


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


def __setup_imgui_font():
    global _IMGUI_WINDOW_FONT
    for font_path in _IMGUI_FONT_CANDIDATES:
        if os.path.isfile(font_path):
            _IMGUI_WINDOW_FONT = font_path
            return

    logging.warning('Не найден шрифт с кириллицей для imgui')
    
__setup_imgui_font()




def set_window_icon(
    window,
    image : Image
) -> None:

    resolutions = (
        16, 20, 24, 28,
        32, 40, 48, 56,
        64, 96, 128, 256
    )

    image = image.convert("RGBA")

    icons = [
        image.resize(
            (resolution, resolution),
            resample=ImageModule.Resampling.LANCZOS
        )
        for resolution in resolutions
    ]

    glfw.set_window_icon(window, len(icons), icons)


def apply_theme_for_header_from_system(window) -> bool:
    if sys.platform != "win32" or not window:
        return False

    import winreg
    from ctypes import wintypes

    hwnd = glfw.get_win32_window(window)

    if not hwnd:
        return False

    # Read Windows application theme
    registry_path = (
        r"Software\Microsoft\Windows"
        r"\CurrentVersion\Themes\Personalize"
    )

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            registry_path
        ) as key:

            light_mode, _ = winreg.QueryValueEx(
                key,
                "AppsUseLightTheme"
            )

    except FileNotFoundError:
        light_mode = 1

    # Initialize Windows DWM API
    dwmapi = ctypes.WinDLL("dwmapi")

    dwm_set_window_attribute = dwmapi.DwmSetWindowAttribute

    dwm_set_window_attribute.argtypes = (
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD
    )

    dwm_set_window_attribute.restype = ctypes.c_long

    # Select attribute according to Windows build
    build_number = sys.getwindowsversion().build

    DWMWA_USE_IMMERSIVE_DARK_MODE = (
        20 if build_number >= 19041 else 19
    )

    # Apply system theme
    dark_mode = wintypes.BOOL(light_mode == 0)

    result = dwm_set_window_attribute(
        hwnd,
        DWMWA_USE_IMMERSIVE_DARK_MODE,
        ctypes.byref(dark_mode),
        ctypes.sizeof(dark_mode)
    )

    return result == 0


def _get_monitor_bounds(position : Point2i, size : Size2i) -> Tuple[Point2i, Size2i]:
    """Choose the monitor containing the largest part of the window."""
    x, y       = position
    window_box = (x, y, x + size[0], y + size[1])

    best_bounds = None
    best_area   = -1.0
    for monitor in glfw.get_monitors():
        mode = glfw.get_video_mode(monitor)
        if not mode:
            continue

        left, top     = glfw.get_monitor_pos(monitor)
        width, height = mode.size
        visible       = m_bbox2.clip(window_box, (left, top), (left + width, top + height))
        area          = m_bbox2.area(visible)
        if area > best_area:
            best_bounds = (left, top), (width, height)
            best_area   = area

    if best_bounds is None:
        raise RuntimeError('Could not determine monitor bounds.')

    return best_bounds


@dataclass
class _WindowPlacement:
    position  : Point2i
    size      : Size2i
    maximized : bool
    decorated : bool


@dataclass
class GanymedeWindowSettings:
    apply_theme_from_system : bool
    
    icon : Optional[Image] = field(default=None)
    
    font_size : int = field(default=14)


class GanymedeWindow:
    __IMGUI_AUX_LOGGER  = logging.getLogger('ganymede.imgui_auxiliary')
    __IMGUI_WINDOW_FONT = _IMGUI_WINDOW_FONT

    __window_name  : str
    __processor    : IGanymedeWindowDrawProcessor
    
    __window_settings : Optional[GanymedeWindowSettings]
    __saved_placement : Optional[_WindowPlacement]
    
    __stop_flag    : Event
    __thread       : Thread

    __input_events   : List[InputEvent]
    __press_captured : Dict[Union[Tuple[KeyboardKey, int], MouseButton], bool]

    impl : Optional['GlfwRenderer']


    def __init__(
        self,
        window_name : str,
        processor   : IGanymedeWindowDrawProcessor,
        window_settings : Optional[GanymedeWindowSettings] = None
    ):
        self.__window_name     = window_name
        self.__processor       = processor
        
        if window_settings is None:
            window_settings = GanymedeWindowSettings(True)
        self.__window_settings = window_settings
        self.__saved_placement = None
        
        self.__stop_flag    = Event()
        self.__thread       = Thread(target=self.__process, daemon=True)

        self.__input_events   = []
        self.__press_captured = {}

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
                self.__window_settings.font_size,
                None,
                ranges
            )
        except Exception:
            self.__IMGUI_AUX_LOGGER.warning(
                f'Could not load font {self.__IMGUI_WINDOW_FONT}.'
            )

        self.impl = GlfwRenderer(self.window)
        resources.callback(self.impl.shutdown)


    def __init_input(self) -> None:
        def on_key(window, key : int, scancode : int, action : int, mods : int) -> None:
            event = KeyboardEvent(KeyboardKey(key), InputActionType(action), scancode, mods)
            self.__input_events.append(event)
            # ImGui uses the key code as an array index.
            if previous_key is not None and event.key != KeyboardKey.UNKNOWN:
                previous_key(window, key, scancode, action, mods)

        def on_mouse_button(window, button : int, action : int, mods : int) -> None:
            position = glfw.get_cursor_pos(window)
            event    = MouseEvent(MouseButton(button), InputActionType(action), position, mods)
            self.__input_events.append(event)
            if previous_mouse_button is not None:
                previous_mouse_button(window, button, action, mods)

        def on_scroll(window, offset_x : float, offset_y : float) -> None:
            position = glfw.get_cursor_pos(window)
            self.__input_events.append(MouseScrollEvent(offset_x, offset_y, position))
            if previous_scroll is not None:
                previous_scroll(window, offset_x, offset_y)

        # Keep the callbacks installed by the ImGui renderer.
        previous_key          = glfw.set_key_callback(self.window, on_key)
        previous_mouse_button = glfw.set_mouse_button_callback(self.window, on_mouse_button)
        previous_scroll       = glfw.set_scroll_callback(self.window, on_scroll)


    def __filter_input_events(self, capture_mouse : bool, capture_keyboard : bool) -> List[InputEvent]:
        events : List[InputEvent] = []
        for event in self.__input_events:
            captured = capture_keyboard if isinstance(event, KeyboardEvent) else capture_mouse

            if isinstance(event, (KeyboardEvent, MouseEvent)):
                # Focus or hover may change between a press and its release.
                control = (event.key, event.scancode) if isinstance(event, KeyboardEvent) else event.button
                if event.action == InputActionType.PRESS:
                    self.__press_captured[control] = captured
                elif event.action == InputActionType.RELEASE:
                    captured = self.__press_captured.pop(control, captured)
                elif event.action == InputActionType.REPEAT:
                    captured = captured or self.__press_captured.get(control, False)

            if not captured:
                events.append(event)

        return events


    def __get_info(self) -> WindowInfo:
        width, height = glfw.get_framebuffer_size(self.window)
        pos_x, pos_y  = glfw.get_window_pos(self.window)

        scale = None
        if hasattr(glfw, 'get_window_content_scale'):
            scale_x, _ = glfw.get_window_content_scale(self.window)
            if isfinite(scale_x) and scale_x > 0.0:
                scale = scale_x

        return WindowInfo(width, height, pos_x, pos_y, scale)


    def __reload_font_size(self, font_size : int):     
        io = imgui.get_io()

        # Очищаем атлас шрифтов
        io.fonts.clear()

        # Загружаем новый шрифт с поддержкой кириллицы
        io.fonts.add_font_from_file_ttf(
            _IMGUI_WINDOW_FONT,
            font_size,
            None,
            glyph_ranges=io.fonts.get_glyph_ranges_cyrillic()
        )

        # Сбрасываем глобальное масштабирование
        io.font_global_scale = 1.0

        # Пересоздаем текстуру шрифтов на GPU
        self.impl.refresh_font_texture()
        imgui.get_io().font_global_scale = 1.0


    def __apply_window_mode(self, mode : WindowMode) -> None:
        saved = self.__saved_placement
        if mode == WindowMode.BORDERLESS_WINDOWED and saved is None:
            # GLFW places windows in screen coordinates, which can differ from framebuffer pixels.
            position = glfw.get_window_pos(self.window)
            size     = glfw.get_window_size(self.window)
            origin, resolution = _get_monitor_bounds(position, size)

            maximized = bool(glfw.get_window_attrib(self.window, glfw.MAXIMIZED))
            decorated = bool(glfw.get_window_attrib(self.window, glfw.DECORATED))
            if maximized:
                glfw.restore_window(self.window)
                position = glfw.get_window_pos(self.window)
                size     = glfw.get_window_size(self.window)

            self.__saved_placement = _WindowPlacement(position, size, maximized, decorated)
            glfw.set_window_attrib(self.window, glfw.DECORATED, glfw.FALSE)
            glfw.set_window_monitor(self.window, None, *origin, *resolution, glfw.DONT_CARE)

        elif mode == WindowMode.WINDOW and saved is not None:
            glfw.set_window_attrib(self.window, glfw.DECORATED, saved.decorated)
            glfw.set_window_monitor(self.window, None, *saved.position, *saved.size, glfw.DONT_CARE)
            if saved.maximized:
                glfw.maximize_window(self.window)

            self.__saved_placement = None


    def __draw_frame(self, info : WindowInfo, renderer : NumpyImageRenderer) -> None:
        input_events = self.__input_events
        if self.impl is not None:
            import imgui

            self.impl.process_inputs()
            # ImGui updates its capture flags in new_frame, before either processor runs.
            imgui.new_frame()
            if input_events:
                io = imgui.get_io()
                input_events = self.__filter_input_events(io.want_capture_mouse, io.want_capture_keyboard)

        mode = WindowMode.WINDOW if self.__saved_placement is None else WindowMode.BORDERLESS_WINDOWED
        context = WindowContext(
            info, renderer, input_events,
            cursor_position=glfw.get_cursor_pos(self.window),
            cursor_inside=bool(glfw.get_window_attrib(self.window, glfw.HOVERED)),
            window_mode=mode
        )
        self.__input_events.clear()
        gl.glViewport(0, 0, info.width, info.height)
        try:
            context.draw_background_color(*self.backgroundColor)
            self.__processor.draw_process(context)
        finally:
            context._end_draw()

        if self.impl is not None:
            self.__processor.imgui_process(context)
            imgui.render()
            self.impl.render(imgui.get_draw_data())

        glfw.swap_buffers(self.window)
        # Resize between frames so both processors use the same framebuffer dimensions.
        self.__apply_window_mode(context.get_current_window_mode())
        
        reload_font_size = context.get_reload_imgui_font_size()
        if not reload_font_size is None:
            self.__reload_font_size(reload_font_size)
            


    def __init_settings(
        self
    ):
        if self.__window_settings is None:
            return
        
        # иконка
        if not self.__window_settings.icon is None:
            icon = self.__window_settings.icon
            set_window_icon(self.window, icon)
            
        if self.__window_settings.apply_theme_from_system:
            apply_theme_for_header_from_system(self.window)


    def __process(self) -> None:
        with ExitStack() as resources:
            resources.callback(self.__stop_flag.set)
            self.window = impl_glfw_init(self.__window_name)
            
            self.__init_settings()
            
            resources.callback(glfw.terminate)
            resources.callback(glfw.destroy_window, self.window)

            if type(self.__processor).imgui_process is not IGanymedeWindowDrawProcessor.imgui_process:
                self.__init_imgui(resources)

            self.__init_input()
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
