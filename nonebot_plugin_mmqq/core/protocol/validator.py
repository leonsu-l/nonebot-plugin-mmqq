"""协议校验器：对入站 MessagePacket 做严格校验。"""

from __future__ import annotations

from typing import Optional

from .constants import (
    REQUIRED_DATA_FIELDS_CHAT,
    REQUIRED_PACKET_FIELDS,
    VALID_DIRECTIONS,
    VALID_TYPES,
    MessageType,
)
from .models import MessagePacket


class ValidationError(Exception):
    """校验失败异常——附带人可读 reason。"""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def validate_packet(
    packet: MessagePacket,
    *,
    expected_direction: Optional[str] = None,
    bound_source: Optional[str] = None,
) -> None:
    """校验 MessagePacket 的合法性。

    Args:
        packet: 待校验包。
        expected_direction: 如不为 None，则要求 packet.direction 与之一致。
        bound_source: 已认证连接绑定的 serverId；若不为 None，
                      则要求 packet.source == bound_source（防篡改）。

    Raises:
        ValidationError: 校验不通过时抛出。
    """

    # 1) 必填字段非空
    for field_name in REQUIRED_PACKET_FIELDS:
        value = getattr(packet, field_name, "")
        if not value:
            raise ValidationError(f"Missing required field: {field_name}")

    # 2) type 白名单
    if packet.type not in VALID_TYPES:
        raise ValidationError(
            f"Invalid type '{packet.type}', allowed: {', '.join(sorted(VALID_TYPES))}"
        )

    # 3) direction 白名单
    if packet.direction not in VALID_DIRECTIONS:
        raise ValidationError(
            f"Invalid direction '{packet.direction}', allowed: {', '.join(sorted(VALID_DIRECTIONS))}"
        )

    # 4) direction 约束
    if expected_direction and packet.direction != expected_direction:
        raise ValidationError(
            f"Direction mismatch: expected '{expected_direction}', got '{packet.direction}'"
        )

    # 5) source 绑定约束
    if bound_source and packet.source != bound_source:
        raise ValidationError(
            f"Source mismatch: bound '{bound_source}', got '{packet.source}'"
        )

    # 6) chat 消息要求 data.text 非空
    if packet.type == MessageType.CHAT:
        if packet.data is None:
            raise ValidationError("Chat message must contain 'data'")
        for field_name in REQUIRED_DATA_FIELDS_CHAT:
            value = getattr(packet.data, field_name, "")
            if not value:
                raise ValidationError(f"Chat data missing required field: {field_name}")
