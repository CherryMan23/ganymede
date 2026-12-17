# python
from math      import isfinite
from threading import get_ident
from typing    import List, Optional, Sequence, Tuple
# 3rd party
import numpy as np
import OpenGL.GL as gl
# project
import ganymede.math.bbox2 as m_bbox2
from ganymede.imaging.auxiliary  import get_channels_of_numpy
from ganymede.imaging.data       import ImageType
from ganymede.imaging.processing import roi_bbox
from ganymede.math.primitives    import BBox2, Point2, is_bbox2
from ganymede.numpy.validation   import is_image_shape

from .input_event          import InputEvent
from .numpy_image_renderer import NumpyImageRenderer
from .window_info          import WindowInfo
from .window_mode          import WindowMode


class WindowContext:
    """Window state shared by the drawing and ImGui callbacks of one frame."""

    __info            : WindowInfo
    __renderer        : Optional[NumpyImageRenderer]
    __thread_id       : int
    __input_events    : Tuple[InputEvent, ...]
    __cursor_position : Point2
    __cursor_inside   : bool
    __window_mode     : WindowMode
    
    __reload_imgui_font_size : Optional[int]


    def __init__(
        self,
        info            : WindowInfo,
        renderer        : NumpyImageRenderer,
        input_events    : Sequence[InputEvent] = (),
        cursor_position : Point2 = (0.0, 0.0),
        cursor_inside   : bool = False,
        window_mode     : WindowMode = WindowMode.WINDOW
    ):
        self.__info            = info
        self.__renderer        = renderer
        self.__thread_id       = get_ident()
        self.__input_events    = tuple(input_events)
        self.__cursor_position = cursor_position
        self.__cursor_inside   = cursor_inside
        self.__window_mode     = window_mode
        
        self.__reload_imgui_font_size = None
        

    def __get_renderer(self) -> NumpyImageRenderer:
        if self.__renderer is None or get_ident() != self.__thread_id:
            raise RuntimeError('Drawing is only allowed inside draw_process on the window thread.')

        return self.__renderer


    def _end_draw(self) -> None:
        self.__renderer = None


    def get_info(self) -> WindowInfo:
        return self.__info


    def set_borderless_windowed(self) -> None:
        """Cover the current monitor without borders after this frame."""
        self.__window_mode = WindowMode.BORDERLESS_WINDOWED


    def set_windowed(self) -> None:
        """Restore the previous window position and size after this frame."""
        self.__window_mode = WindowMode.WINDOW


    def reload_imgui_font_size(self, font_size : int):
        self.__reload_imgui_font_size = font_size
        
        
    def get_reload_imgui_font_size(self) -> Optional[int]:
        return self.__reload_imgui_font_size
        

    def get_current_window_mode(self) -> WindowMode:
        """Return the selected mode, including changes requested during this frame."""
        return self.__window_mode


    def get_cursor_position(self) -> Point2:
        """Return the unclamped cursor position relative to the top left of the window content area."""
        return self.__cursor_position


    def is_cursor_inside(self) -> bool:
        """Return whether the cursor is directly over the window content area this frame."""
        return self.__cursor_inside


    def get_input_events(self) -> List[InputEvent]:
        """Return key, mouse button and scroll events since the previous draw in arrival order.

        Events captured by ImGui are excluded. Releases follow the original
        press even if capture changes. Each call returns a new list of the
        same events for this frame.
        """
        return list(self.__input_events)


    def draw_background_color(self, r : float, g : float, b : float, a : float = 1.0) -> None:
        """Clear the frame with an RGBA color in [0, 1], replacing earlier draws."""
        self.__get_renderer()
        if not all(0.0 <= value <= 1.0 for value in (r, g, b, a)):
            raise ValueError(f'Expected RGBA components in [0, 1], got {(r, g, b, a)}.')

        gl.glClearColor(r, g, b, a)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)


    def draw_numpy_image(
        self,
        image          : np.ndarray,
        image_type     : ImageType,
        draw_coord     : BBox2,
        roi_coord      : Optional[BBox2] = None,
        draw_normalize : bool = False,
        roi_normalize  : bool = False
    ) -> None:
        """Stretch an image or its ROI into a framebuffer rectangle.

        Coordinates are (left, top, right, bottom) from the top left, with exclusive
        right and bottom edges. Each normalized box uses [0, 1] on its own axes.
        ROI coordinates are truncated to whole pixels after conversion to image space.
        Pixels must be uint8 (0..255) or float32 (0..1) with straight alpha.
        """
        renderer = self.__get_renderer()
        is_image_shape(image, 'image')
        if image.dtype not in (np.uint8, np.float32):
            raise ValueError(f'Expected uint8 or float32 image, got {image.dtype}.')

        if not isinstance(image_type, ImageType) or image_type == ImageType.UNKNOWN:
            raise ValueError(f'Expected a known ImageType, got {image_type}.')

        if not image.size or get_channels_of_numpy(image) != image_type.get_channels():
            raise ValueError(f'Invalid image shape {image.shape} for {image_type.name}.')

        if not is_bbox2(draw_coord) or not all(map(isfinite, draw_coord)):
            raise ValueError(f'Expected a finite draw rectangle, got {draw_coord}.')

        left, top, right, bottom = draw_coord
        if left >= right or top >= bottom:
            raise ValueError(f'Expected a positive draw area, got {draw_coord}.')

        if draw_normalize:
            if min(left, top) < 0.0 or max(right, bottom) > 1.0:
                raise ValueError(f'Expected normalized draw coordinates in [0, 1], got {draw_coord}.')
        else:
            window_box = (0, 0, self.__info.width, self.__info.height)
            draw_coord = m_bbox2.normalize_on_contour(draw_coord, window_box)

        if roi_coord is not None:
            if not is_bbox2(roi_coord) or not all(map(isfinite, roi_coord)):
                raise ValueError(f'Expected a finite ROI, got {roi_coord}.')

            image = roi_bbox(image, roi_coord, normalized=roi_normalize)
            if not image.size:
                raise ValueError(f'ROI {roi_coord} contains no pixels.')

        renderer.draw(image, image_type, draw_coord)
