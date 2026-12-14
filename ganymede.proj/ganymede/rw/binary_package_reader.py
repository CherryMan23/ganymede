"""Sequential reader for packed binary fields."""

from operator import index
from struct import Struct
from typing import cast

from ganymede.rw._binary_format import (
    FLOAT32, FLOAT64, BytesLike, OrderInput, order_name, snapshot_bytes,
)
from ganymede.rw.byte_order import ByteOrder


class BinaryPackageReader:
    def __init__(
        self,
        binary_array: BytesLike,
        byteorder: OrderInput = ByteOrder.LITTLE,
    ):
        self._position = 0
        self.binary_array = binary_array
        self.byteorder = byteorder

    @property
    def byteorder(self) -> ByteOrder:
        return ByteOrder.LITTLE if self._order == "little" else ByteOrder.BIG

    @byteorder.setter
    def byteorder(self, value: OrderInput) -> None:
        self._order = order_name(value)

    @property
    def float_read_symbol(self) -> str:
        return FLOAT32[self._order].format

    @float_read_symbol.setter
    def float_read_symbol(self, value: str) -> None:
        if value not in ("<f", ">f"):
            raise ValueError("Use '<f' or '>f' for binary32")
        self.byteorder = "little" if value == "<f" else "big"

    @property
    def binary_array(self) -> bytes:
        return self._data

    @binary_array.setter
    def binary_array(self, value: BytesLike) -> None:
        data = snapshot_bytes(value)
        if self._position > len(data):
            raise ValueError("Current position is outside the new buffer")
        self._data = data

    @property
    def curr_pos(self) -> int:
        return self._position

    @curr_pos.setter
    def curr_pos(self, position: int) -> None:
        self.seek(position)

    def seek(self, position: int) -> None:
        position = index(position)
        if not 0 <= position <= len(self._data):
            raise ValueError(f"Position {position} outside buffer of {len(self._data)} bytes")
        self._position = position

    def remaining(self) -> int:
        return len(self._data) - self._position

    def _checked_end(self, count: int) -> int:
        count = index(count)
        if count < 0:
            raise ValueError(f"Negative byte count: {count}")
        if count > self.remaining():
            raise EOFError(
                f"Need {count} bytes at offset {self._position}, "
                f"have {self.remaining()} of {len(self._data)}"
            )
        return self._position + count

    def read_bytes(self, count: int) -> bytes:
        end = self._checked_end(count)
        result = self._data[self._position:end]
        self._position = end
        return result

    def read_bytes_remain(self) -> bytes:
        """Return the remaining bytes as a slice and advance to EOF."""
        return self.read_bytes(self.remaining())

    def read_bytes_remain_view(self) -> memoryview:
        """Return a read-only view of the remaining bytes and advance to EOF."""
        result = memoryview(self._data)[self._position:]
        self._position = len(self._data)
        return result

    def read_int(self, count: int, signed: bool = False) -> int:
        end = self._checked_end(count)
        raw = self._data[self._position:end]
        value = int.from_bytes(raw, byteorder=self._order, signed=signed)
        self._position = end
        return value

    def read_uint8(self) -> int:
        '''
        Reads 8-bit unsigned integer value.

        Returns:
            int: 8-bit unsigned integer value.
        '''
        return self.read_int(1, signed=False)

    def read_int8(self) -> int:
        '''
        Reads 8-bit signed integer value.

        Returns:
            int: 8-bit signed integer value.
        '''
        return self.read_int(1, signed=True)

    def read_uint16(self) -> int:
        '''
        Reads 16-bit unsigned integer value.

        Returns:
            int: 16-bit unsigned integer value.
        '''
        return self.read_int(2, signed=False)

    def read_int16(self) -> int:
        '''
        Reads 16-bit signed integer value.

        Returns:
            int: 16-bit signed integer value.
        '''
        return self.read_int(2, signed=True)

    def read_uint32(self) -> int:
        '''
        Reads 32-bit unsigned integer value.

        Returns:
            int: 32-bit unsigned integer value.
        '''
        return self.read_int(4, signed=False)

    def read_int32(self) -> int:
        '''
        Reads 32-bit signed integer value.

        Returns:
            int: 32-bit signed integer value.
        '''
        return self.read_int(4, signed=True)

    def read_uint64(self) -> int:
        '''
        Reads 64-bit unsigned integer value.

        Returns:
            int: 64-bit unsigned integer value.
        '''
        return self.read_int(8, signed=False)

    def read_int64(self) -> int:
        '''
        Reads 64-bit signed integer value.

        Returns:
            int: 64-bit signed integer value.
        '''
        return self.read_int(8, signed=True)

    def _read_float(self, codec: Struct) -> float:
        end = self._checked_end(codec.size)
        value = cast(float, codec.unpack_from(self._data, self._position)[0])
        self._position = end
        return value

    def read_float32(self) -> float:
        return self._read_float(FLOAT32[self._order])

    def read_float64(self) -> float:
        return self._read_float(FLOAT64[self._order])
