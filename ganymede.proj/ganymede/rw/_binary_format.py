"""Wire formats shared by the binary package reader and writer."""

from struct import Struct
from typing import Literal

from ganymede.rw.byte_order import ByteOrder


OrderName = Literal["little", "big"]
OrderInput = ByteOrder | OrderName
BytesLike = bytes | bytearray | memoryview

FLOAT32 = {"little": Struct("<f"), "big": Struct(">f")}
FLOAT64 = {"little": Struct("<d"), "big": Struct(">d")}


def order_name(order: OrderInput) -> OrderName:
    if order is ByteOrder.LITTLE or order == "little":
        return "little"
    if order is ByteOrder.BIG or order == "big":
        return "big"
    raise ValueError(f"Unsupported byte order: {order!r}")


def snapshot_bytes(data: BytesLike) -> bytes:
    if isinstance(data, bytes):
        return data
    return memoryview(data).tobytes()
