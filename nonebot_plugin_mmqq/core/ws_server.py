"""WebSocket 传输层：连接握手、JWT 鉴权、收发消息。

职责边界：
- 仅负责网络 I/O、首包鉴权、连接生命周期。
- 协议校验委托给 ``protocol.validator``。
- 连接索引委托给 ``connection.ConnectionRegistry``。
- 业务路由由上层 ``bridge_manager`` 负责。
"""

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable

import jwt
from jwt import InvalidTokenError
from websockets.asyncio.server import ServerConnection, serve

from .connection import ConnectionRegistry
from .protocol import (
    Direction,
    MessagePacket,
    MessageType,
    ValidationError,
    validate_packet,
)

logger = logging.getLogger("MC_QQ_Bridge")


class WebSocketServer:
    """WebSocket 服务端——传输层。"""

    def __init__(
        self,
        on_mc_message: Callable[[MessagePacket, str], Awaitable[None]],
        *,
        ws_host: str = "127.0.0.1",
        ws_port: int = 8765,
        ws_path: str = "/mc",
        jwt_secret: str = "",
        jwt_algorithm: str = "HS256",
        registry: ConnectionRegistry | None = None,
    ):
        if not jwt_secret:
            raise ValueError("JWT secret is required for WebSocket authentication.")
        self.host = ws_host
        self.port = ws_port
        self.path = ws_path
        self.jwt_secret = jwt_secret
        self.jwt_algorithm = jwt_algorithm
        self._on_mc_message = on_mc_message
        self.registry = registry or ConnectionRegistry()

    # -- 启动 -----------------------------------------------------------------

    async def start(self) -> None:
        """启动 WS 服务端，阻塞运行直到被取消。"""
        async with serve(self._handle_connection, self.host, self.port):
            logger.info(
                "WebSocket 服务已启动，监听 %s:%s%s", self.host, self.port, self.path
            )
            await asyncio.get_running_loop().create_future()

    # -- 连接处理 --------------------------------------------------------------

    async def _handle_connection(self, conn: ServerConnection) -> None:
        """处理单个 WS 连接的完整生命周期。"""
        # 路径校验
        if self._get_path(conn) != self.path:
            await conn.close(code=1008, reason="Invalid path")
            return

        # 首包鉴权
        server_id = await self._do_auth(conn)
        if not server_id:
            return

        self.registry.register(conn, server_id)

        try:
            async for raw in conn:
                await self._handle_raw_message(raw, server_id)
        except Exception:
            logger.exception("[WS] 消息处理异常，连接将关闭 serverId=%s", server_id)
        finally:
            self.registry.unregister(conn)

    # -- 鉴权 -----------------------------------------------------------------

    async def _do_auth(self, conn: ServerConnection) -> str:
        """等待首包并完成 JWT 鉴权，返回 serverId（失败返回空串）。"""
        try:
            first_raw = await asyncio.wait_for(conn.recv(), timeout=10)
        except asyncio.TimeoutError:
            await conn.close(code=1008, reason="Auth timeout")
            return ""

        text = self._normalize(first_raw)
        payload = self._parse_json(text)
        if payload is None:
            await conn.close(code=1008, reason="Auth requires JSON")
            return ""

        token = self._extract_token(payload)
        if not token:
            await conn.close(code=1008, reason="Missing token")
            return ""

        try:
            claims = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
        except InvalidTokenError:
            await conn.close(code=1008, reason="Invalid token")
            return ""

        server_id = str(claims.get("serverId") or "").strip()
        if not server_id:
            await conn.close(code=1008, reason="Token missing serverId")
            return ""

        # 首包如果不是纯 auth 包，当作业务消息继续处理
        if payload.get("type") != MessageType.AUTH:
            await self._handle_raw_message(text, server_id)

        return server_id

    # -- 消息处理 --------------------------------------------------------------

    async def _handle_raw_message(self, raw: Any, bound_server_id: str) -> None:
        """解析、校验、分发一条原始消息。"""
        text = self._normalize(raw)
        payload = self._parse_json(text)
        if payload is None:
            logger.warning("[WS] 丢弃非 JSON 消息 serverId=%s", bound_server_id)
            return

        # 忽略重复认证包
        if payload.get("type") == MessageType.AUTH:
            logger.debug("[WS] 忽略重复 auth 包 serverId=%s", bound_server_id)
            return

        packet = MessagePacket.from_dict(payload)

        try:
            validate_packet(
                packet,
                expected_direction=Direction.MC2QQ,
                bound_source=bound_server_id,
            )
        except ValidationError as exc:
            logger.warning("[WS] 校验失败: %s (serverId=%s)", exc.reason, bound_server_id)
            return

        await self._on_mc_message(packet, bound_server_id)

    # -- 向 MC 发送 -----------------------------------------------------------

    async def send_to_mc(self, server_id: str, packet: MessagePacket) -> int:
        """序列化并发送到指定 serverId，返回成功连接数。"""
        payload_str = json.dumps(packet.to_dict(), ensure_ascii=False)
        count = await self.registry.send_to_server(server_id, payload_str)
        if count:
            logger.info("[WS] 已向 serverId=%s 推送 (%d 连接)", server_id, count)
        return count

    # -- 工具方法 --------------------------------------------------------------

    @staticmethod
    def _normalize(msg: Any) -> str:
        if isinstance(msg, bytes):
            return msg.decode("utf-8", errors="replace")
        return str(msg)

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any] | None:
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else None
        except (json.JSONDecodeError, TypeError):
            return None

    @staticmethod
    def _extract_token(payload: dict[str, Any]) -> str:
        if isinstance(payload.get("token"), str):
            return payload["token"].strip()
        meta = payload.get("meta")
        if isinstance(meta, dict) and isinstance(meta.get("token"), str):
            return meta["token"].strip()
        return ""

    @staticmethod
    def _get_path(conn: ServerConnection) -> str:
        request = getattr(conn, "request", None)
        return getattr(request, "path", "")