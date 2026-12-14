# python
from unittest import SkipTest, TestCase
# 3rd party
import glfw
import numpy as np
import OpenGL.GL as gl
# project
from ganymede.imaging.data import ImageType
from ganymede.ui           import WindowContext, WindowInfo, impl_glfw_init
from ganymede.ui.numpy_image_renderer import NumpyImageRenderer


class WindowOpenGLTest(TestCase):
    def setUp(self) -> None:
        if not glfw.init():
            raise SkipTest('GLFW display unavailable.')

        self.addCleanup(glfw.terminate)
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        window = impl_glfw_init('Ganymede test', 320, 160)
        self.addCleanup(glfw.destroy_window, window)

        self.info = WindowInfo(*glfw.get_framebuffer_size(window))
        gl.glViewport(0, 0, self.info.width, self.info.height)
        renderer = NumpyImageRenderer()
        self.addCleanup(renderer.close)
        self.context = WindowContext(self.info, renderer)


    def __read_rgb(self, width : int, height : int) -> np.ndarray:
        data = gl.glReadPixels(0, self.info.height - height, width, height, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
        return np.frombuffer(data, dtype=np.uint8).reshape(height, width, 4)[::-1, :, :3]


    def test_formats_orientation_and_texture_updates(self) -> None:
        rgb = np.array([
            [[0, 50, 200], [20, 255, 55], [80, 33, 5]],
            [[1, 0, 128], [255, 50, 0], [15, 105, 220]]
        ], dtype=np.uint8)
        gray = rgb[:, :, 0]
        rgba = np.dstack((rgb, np.full_like(gray, 255)))

        for image_type, image in (
            (ImageType.RGB, rgb),
            (ImageType.BGR, rgb[::-1, :, ::-1]),
            (ImageType.GRAY, gray),
            (ImageType.GRAY, gray[:, :, None]),
            (ImageType.RGBA, rgba),
            (ImageType.BGRA, rgba[:, :, [2, 1, 0, 3]])
        ):
            with self.subTest(image_type=image_type, shape=image.shape):
                if image_type == ImageType.GRAY:
                    expected = np.repeat(gray[:, :, None], 3, axis=2)
                else:
                    expected = rgb[::-1] if image_type == ImageType.BGR else rgb

                self.context.draw_numpy_image(image, image_type, (0, 0, 3, 2))
                np.testing.assert_allclose(self.__read_rgb(3, 2), expected, atol=1)

                inverted = 1.0 - image.astype(np.float32) / 255.0
                if image_type in (ImageType.RGBA, ImageType.BGRA):
                    inverted[:, :, 3] = 1.0

                self.context.draw_numpy_image(inverted, image_type, (0, 0, 3, 2))
                np.testing.assert_allclose(self.__read_rgb(3, 2), 255 - expected, atol=1)


    def test_roi_row_stride_and_repeated_draws(self) -> None:
        image = np.arange(4 * 7 * 3, dtype=np.uint8).reshape(4, 7, 3)
        self.context.draw_numpy_image(image, ImageType.RGB, (0, 0, 3, 2), (2, 1, 5, 3))
        self.context.draw_numpy_image(
            image.astype(np.float32) / 255.0, ImageType.RGB, (3, 0, 6, 2), (4, 2, 7, 4)
        )

        expected = np.hstack((image[1:3, 2:5], image[2:4, 4:7]))
        np.testing.assert_allclose(self.__read_rgb(6, 2), expected, atol=1)
        self.assertEqual(gl.glGetIntegerv(gl.GL_UNPACK_ROW_LENGTH), 0)


    def test_scaled_roi_and_alpha(self) -> None:
        self.context.draw_background_color(0.0, 0.0, 1.0)
        image = np.zeros((4, 8, 4), dtype=np.uint8)
        image[1:3, 2:5] = (255, 0, 0, 128)
        self.context.draw_numpy_image(
            image, ImageType.RGBA, (2, 1, 8, 5), (0.25, 0.25, 0.625, 0.75), roi_normalize=True
        )

        expected = np.zeros((6, 10, 3), dtype=np.uint8)
        expected[:, :] = (0, 0, 255)
        expected[1:5, 2:8] = (128, 0, 127)
        np.testing.assert_allclose(self.__read_rgb(10, 6), expected, atol=1)
