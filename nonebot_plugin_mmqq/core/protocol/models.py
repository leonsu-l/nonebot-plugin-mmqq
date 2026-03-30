"""协议数据模型：MessageData / MessageMeta / MessagePacket。"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Optional


def _now_ms() -> int:
    return int(time.time() * 1000)


def _to_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


# ---------------------------------------------------------------------------
# MessageData
# ---------------------------------------------------------------------------

@dataclass
class MessageData:
    """消息体，承载业务内容。"""
    text: str = ""
    senderId: str = ""
    senderName: str = ""
    channelId: str = ""
    raw: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MessageData:
        text = _to_str(d.get("text"), "")
        raw = _to_str(d.get("raw"), text)
        return cls(
            text=text,
            senderId=_to_str(d.get("senderId"), ""),
            senderName=_to_str(d.get("senderName"), ""),
            channelId=_to_str(d.get("channelId"), ""),
            raw=raw,
        )

    def display_sender(self, default: str = "MC") -> str:
        return self.senderName or self.senderId or default


# ---------------------------------------------------------------------------
# MessageMeta
# ---------------------------------------------------------------------------

@dataclass
class MessageMeta:
    """可选元信息（首包携带 token 等）。"""
    token: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> MessageMeta:
        if not isinstance(d, dict):
            return cls()
        return cls(token=_to_str(d.get("token"), ""))


# ---------------------------------------------------------------------------
# MessagePacket
# ---------------------------------------------------------------------------

@dataclass
class MessagePacket:
    """统一 WS 消息包。"""
    type: str
    direction: str
    source: str
    target: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    ts: int = field(default_factory=_now_ms)
    data: Optional[MessageData] = None
    meta: Optional[MessageMeta] = None
    ackId: Optional[str] = None

    # -- 序列化 ---------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """转为可 JSON 序列化字典，移除空可选字段。"""
        d: dict[str, Any] = {
            "type": self.type,
            "id": self.id,
            "ts": self.ts,
            "direction": self.direction,
            "source": self.source,
            "target": self.target,
        }
        if self.data is not None:
            d["data"] = asdict(self.data)
        if self.meta is not None:
            d["meta"] = asdict(self.meta)
        if self.ackId is not None:
            d["ackId"] = self.ackId
        return d

    # -- 反序列化 -------------------------------------------------------------

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> MessagePacket:
        """从原始 JSON dict 构建 MessagePacket。

        不做合法性校验——校验由 validator 负责。
        """
        msg_id = _to_str(payload.get("id") or payload.get("messageId"), str(uuid.uuid4()))

        ts_raw = payload.get("ts")
        try:
            ts = int(ts_raw) if ts_raw is not None else _now_ms()
        except (TypeError, ValueError):
            ts = _now_ms()

        data_raw = payload.get("data")
        data = MessageData.from_dict(data_raw) if isinstance(data_raw, dict) else None

        meta_raw = payload.get("meta")
        meta = MessageMeta.from_dict(meta_raw) if isinstance(meta_raw, dict) else None

        return cls(
            type=_to_str(payload.get("type"), ""),
            direction=_to_str(payload.get("direction"), ""),
            source=_to_str(payload.get("source"), ""),
            target=_to_str(payload.get("target"), ""),
            id=msg_id,
            ts=ts,
            data=data,
            meta=meta,
            ackId=_to_str(payload.get("ackId"), "") or None,
        )
