# python
from ctypes import c_void_p
from typing import Optional, Tuple
# 3rd party
import numpy as np
import OpenGL.GL as gl
from OpenGL.GL import shaders
# project
from ganymede.imaging.data    import ImageType
from ganymede.math.primitives import BBox2


_PIXEL_FORMATS = {
    ImageType.GRAY : gl.GL_RED,
    ImageType.RGB  : gl.GL_RGB,
    ImageType.BGR  : gl.GL_BGR,
    ImageType.RGBA : gl.GL_RGBA,
    ImageType.BGRA : gl.GL_BGRA
}

_VERTEX_SHADER = """
#version 330 core
uniform vec4 rect;
out vec2 uv;

void main() {
    uv = vec2(gl_VertexID & 1, gl_VertexID >> 1);
    vec2 pos = mix(rect.xy, rect.zw, uv);
    gl_Position = vec4(pos.x * 2.0 - 1.0, 1.0 - pos.y * 2.0, 0.0, 1.0);
}
"""

_FRAGMENT_SHADER = """
#version 330 core
uniform sampler2D image_texture;
uniform bool grayscale;
in vec2 uv;
out vec4 color;

void main() {
    vec4 pixel = texture(image_texture, uv);
    color = grayscale ? vec4(pixel.rrr, 1.0) : pixel;
}
"""


class NumpyImageRenderer:
    """Reuse the texture and shader program across frames in one OpenGL context."""

    __program   : int
    __vao       : int
    __texture   : int
    __rect      : int
    __grayscale : int

    __texture_shape : Optional[Tuple[int, ...]]


    def __init__(self):
        self.__program = 0
        self.__vao     = 0
        self.__texture = 0

        self.__texture_shape = None


    def __init_resources(self) -> None:
        self.__program = shaders.compileProgram(
            shaders.compileShader(_VERTEX_SHADER, gl.GL_VERTEX_SHADER),
            shaders.compileShader(_FRAGMENT_SHADER, gl.GL_FRAGMENT_SHADER),
            validate=False
        )
        self.__rect      = gl.glGetUniformLocation(self.__program, 'rect')
        self.__grayscale = gl.glGetUniformLocation(self.__program, 'grayscale')

        self.__vao     = gl.glGenVertexArrays(1)
        self.__texture = gl.glGenTextures(1)

        gl.glBindTexture(gl.GL_TEXTURE_2D, self.__texture)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)


    def __upload(self, image : np.ndarray, image_type : ImageType) -> None:
        img_h, img_w = image.shape[:2]
        pixel_format = _PIXEL_FORMATS[image_type]
        pixel_type   = gl.GL_UNSIGNED_BYTE if image.dtype == np.uint8 else gl.GL_FLOAT

        # A rectangular ROI normally keeps the parent image's row stride.
        pixel_size = image_type.get_channels() * image.itemsize
        row_length, remainder = divmod(image.strides[0], pixel_size)
        if (
            row_length < img_w or remainder != 0 or image.strides[1] != pixel_size
            or (image.ndim == 3 and image.strides[2] != image.itemsize)
        ):
            image = np.ascontiguousarray(image)
            row_length = 0

        pixels = image.ctypes.data_as(c_void_p)
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
        try:
            gl.glPixelStorei(gl.GL_UNPACK_ROW_LENGTH, row_length)
            if self.__texture_shape == image.shape:
                gl.glTexSubImage2D(
                    gl.GL_TEXTURE_2D, 0, 0, 0, img_w, img_h, pixel_format, pixel_type, pixels
                )
            else:
                internal_format = gl.GL_R8 if image_type == ImageType.GRAY else gl.GL_RGBA8
                gl.glTexImage2D(
                    gl.GL_TEXTURE_2D, 0, internal_format, img_w, img_h, 0, pixel_format, pixel_type, pixels
                )
                self.__texture_shape = image.shape
        finally:
            gl.glPixelStorei(gl.GL_UNPACK_ROW_LENGTH, 0)
            gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 4)


    def draw(self, image : np.ndarray, image_type : ImageType, rect : BBox2) -> None:
        if not self.__program:
            self.__init_resources()

        gl.glUseProgram(self.__program)
        gl.glBindVertexArray(self.__vao)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.__texture)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFuncSeparate(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA, gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
        try:
            self.__upload(image, image_type)
            gl.glUniform4f(self.__rect, *rect)
            gl.glUniform1i(self.__grayscale, image_type == ImageType.GRAY)
            gl.glDrawArrays(gl.GL_TRIANGLE_STRIP, 0, 4)
        finally:
            gl.glDisable(gl.GL_BLEND)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            gl.glBindVertexArray(0)
            gl.glUseProgram(0)


    def close(self) -> None:
        if self.__texture:
            gl.glDeleteTextures([self.__texture])
            self.__texture = 0
            self.__texture_shape = None

        if self.__vao:
            gl.glDeleteVertexArrays(1, [self.__vao])
            self.__vao = 0

        if self.__program:
            gl.glDeleteProgram(self.__program)
            self.__program = 0
