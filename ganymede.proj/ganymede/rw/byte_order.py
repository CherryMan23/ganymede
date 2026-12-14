"""Standalone ByteOrder definition for the examples and tests."""

from enum import Enum
from typing import Literal


class ByteOrder(Enum):
    LITTLE = "little"
    BIG = "big"

    def get_order_str(self) -> Literal["little", "big"]:
        return "little" if self is ByteOrder.LITTLE else "big"
