"""协议常量：消息类型、方向白名单、必填字段等。"""

from enum import StrEnum


class MessageType(StrEnum):
    """允许的消息类型白名单。"""
    CHAT = "chat"
    COMMAND = "command"
    EVENT = "event"
    SYSTEM = "system"
    PING = "ping"
    AUTH = "auth"


class Direction(StrEnum):
    """允许的消息方向白名单。"""
    QQ2MC = "qq2mc"
    MC2QQ = "mc2qq"


# 必填字段（顶层）
REQUIRED_PACKET_FIELDS: set[str] = {"type", "direction", "source", "target"}

# data 子对象必填字段（chat 类型时）
REQUIRED_DATA_FIELDS_CHAT: set[str] = {"text"}

# 合法的 type 值
VALID_TYPES: set[str] = {t.value for t in MessageType}

# 合法的 direction 值
VALID_DIRECTIONS: set[str] = {d.value for d in Direction}
