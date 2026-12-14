# python
from concurrent.futures import ThreadPoolExecutor
from unittest           import TestCase
from unittest.mock      import Mock, patch
# 3rd party
import numpy as np
# project
from ganymede.imaging.data import ImageType
from ganymede.ui           import IMGUIWindow, IImguiProcessor, GanymedeWindow, WindowContext, WindowInfo
from ganymede.ui.numpy_image_renderer import NumpyImageRenderer


class WindowContextTest(TestCase):
    def setUp(self) -> None:
        self.renderer = Mock(spec=NumpyImageRenderer)
        self.info     = WindowInfo(640, 240, -125, 25, 1.25)
        self.context  = WindowContext(self.info, self.renderer)
        self.image    = np.arange(4 * 8 * 3, dtype=np.uint8).reshape(4, 8, 3)


    def test_independent_coordinate_systems(self) -> None:
        for draw_normalize in (False, True):
            for roi_normalize in (False, True):
                with self.subTest(draw_normalize=draw_normalize, roi_normalize=roi_normalize):
                    self.context.draw_numpy_image(
                        self.image,
                        ImageType.BGR,
                        (0.125, 0.25, 0.75, 1.0) if draw_normalize else (80, 60, 480, 240),
                        (0.25, 0.0, 0.625, 0.75) if roi_normalize else (2, 0, 5, 3),
                        draw_normalize=draw_normalize,
                        roi_normalize=roi_normalize
                    )

                    image, image_type, rect = self.renderer.draw.call_args.args
                    self.assertEqual(rect, (0.125, 0.25, 0.75, 1.0))
                    self.assertEqual(image_type, ImageType.BGR)
                    np.testing.assert_array_equal(image, self.image[:3, 2:5])
                    self.assertTrue(np.shares_memory(image, self.image))


    def test_invalid_images_and_coordinates(self) -> None:
        rect = (0, 0, 1, 1)
        for image, image_type in (
            (self.image, ImageType.UNKNOWN),
            (self.image, ImageType.RGBA),
            (self.image[:0], ImageType.RGB),
            (self.image[..., None], ImageType.RGB),
            (self.image.astype(np.float64), ImageType.RGB)
        ):
            with self.assertRaises(ValueError):
                self.context.draw_numpy_image(image, image_type, rect)

        for invalid in ((0, 0, 0, 1), (0, 1, 1, 0), (0, 0, 2, 1), (0, float('nan'), 1, 1)):
            with self.assertRaises(ValueError):
                self.context.draw_numpy_image(self.image, ImageType.RGB, invalid, draw_normalize=True)
            with self.assertRaises(ValueError):
                self.context.draw_numpy_image(self.image, ImageType.RGB, rect, invalid, roi_normalize=True)

        with self.assertRaises(ValueError):
            self.context.draw_numpy_image(self.image, ImageType.RGB, rect, (0, 0, 0.25, 1))

        self.renderer.draw.assert_not_called()


    def test_background_and_frame_lifetime(self) -> None:
        with patch('ganymede.ui.window_context.gl') as gl:
            self.context.draw_background_color(0.5, 0.0, 1.0)
            gl.glClearColor.assert_called_once_with(0.5, 0.0, 1.0, 1.0)
            gl.glClear.assert_called_once_with(gl.GL_COLOR_BUFFER_BIT)

            with self.assertRaises(ValueError):
                self.context.draw_background_color(0, 0, 0, 1.1)

            with ThreadPoolExecutor(max_workers=1) as executor:
                draw = executor.submit(self.context.draw_background_color, 0, 0, 0)
                with self.assertRaises(RuntimeError):
                    draw.result()

            self.context._end_draw()
            with self.assertRaises(RuntimeError):
                self.context.draw_background_color(0, 0, 0)
            with self.assertRaises(RuntimeError):
                self.context.draw_numpy_image(self.image, ImageType.RGB, (0, 0, 1, 1))

        self.assertIs(self.context.get_info(), self.info)


    def test_legacy_processor(self) -> None:
        class LegacyProcessor(IImguiProcessor):
            def process(self, window_info : WindowInfo) -> None:
                self.info = window_info

        processor = LegacyProcessor()
        processor.draw_process(self.context)
        processor.imgui_process(self.context)
        self.assertIs(processor.info, self.info)
        self.assertIs(IMGUIWindow, GanymedeWindow)
