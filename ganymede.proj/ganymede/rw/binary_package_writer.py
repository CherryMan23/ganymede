"""Sequential writer for packed binary fields."""

from ganymede.rw._binary_format import (
    FLOAT32, FLOAT64, BytesLike, OrderInput, OrderName, order_name, snapshot_bytes,
)


class BinaryPackageWriter:
    def __init__(self, byteorder: OrderInput = "little"):
        self.bytearray_list: list[bytes] = []
        self.byteorder = byteorder

    @property
    def byteorder(self) -> OrderName:
        return self._order

    @byteorder.setter
    def byteorder(self, value: OrderInput) -> None:
        self._order = order_name(value)

    def write_bytes(self, bytes: BytesLike) -> None:
        # Keep the original keyword argument and capture mutable buffers now.
        self.bytearray_list.append(snapshot_bytes(bytes))

    def write_int(self, value: int, length: int, signed: bool = True) -> None:
        self.write_bytes(value.to_bytes(length, self.byteorder, signed=signed))

    def write_uint8(self, value: int) -> None:
        self.write_int(value, 1, signed=False)

    def write_int8(self, value: int) -> None:
        self.write_int(value, 1, signed=True)

    def write_uint16(self, value: int) -> None:
        self.write_int(value, 2, signed=False)

    def write_int16(self, value: int) -> None:
        self.write_int(value, 2, signed=True)

    def write_uint32(self, value: int) -> None:
        self.write_int(value, 4, signed=False)

    def write_int32(self, value: int) -> None:
        self.write_int(value, 4, signed=True)

    def write_uint64(self, value: int) -> None:
        self.write_int(value, 8, signed=False)

    def write_int64(self, value: int) -> None:
        self.write_int(value, 8, signed=True)

    def write_float32(self, value: float) -> None:
        self.write_bytes(FLOAT32[self.byteorder].pack(value))

    def write_float64(self, value: float) -> None:
        self.write_bytes(FLOAT64[self.byteorder].pack(value))

    def form_package(self) -> bytes:
        return bytes().join(self.bytearray_list)
