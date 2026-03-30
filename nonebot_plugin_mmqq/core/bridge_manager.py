"""桥接管理器：双向消息桥核心调度层。

职责：
- 接收来自 WS 层的已校验 MC 消息 → 通过路由确定目标 QQ 群 → 调用适配器回调发送。
- 接收来自适配器的 QQ 消息 → 通过路由确定目标 serverId → 构建协议包 → 调用 WS 层发送。
"""

from __future__ import annotations

import logging
from typing import Awaitable, Callable

from .protocol import Direction, MessageData, MessagePacket, MessageType
from .routing import BridgeRouter
from .ws_server import WebSocketServer

logger = logging.getLogger("MC_QQ_Bridge")

# 适配器需要提供的 QQ 发送回调签名
SendToQQCallback = Callable[[str, int], Awaitable[None]]


class MCBridgeManager:
    """双向消息桥管理器。"""

    def __init__(
        self,
        send_to_qq: SendToQQCallback,
        router: BridgeRouter,
        *,
        ws_host: str,
        ws_port: int,
        ws_path: str,
        jwt_secret: str,
        jwt_algorithm: str,
    ) -> None:
        self._send_to_qq = send_to_qq
        self._router = router
        self.ws_server = WebSocketServer(
            on_mc_message=self._on_mc_message,
            ws_host=ws_host,
            ws_port=ws_port,
            ws_path=ws_path,
            jwt_secret=jwt_secret,
            jwt_algorithm=jwt_algorithm,
        )

    # -- 生命周期 --------------------------------------------------------------

    async def start(self) -> None:
        """启动 WebSocket 服务。"""
        await self.ws_server.start()

    # -- MC → QQ (入站) -------------------------------------------------------

    async def _on_mc_message(self, packet: MessagePacket, server_id: str) -> None:
        """WS 层回调：已校验的 MC 消息到达。"""
        if packet.type != MessageType.CHAT:
            logger.debug("[Bridge] 忽略非 chat 消息 type=%s", packet.type)
            return

        target_groups = self._router.groups_for_server(server_id)
        if not target_groups:
            logger.warning("[Bridge] serverId=%s 无对应 QQ 群路由", server_id)
            return

        # 格式化为可读文本
        sender = packet.data.display_sender("MC") if packet.data else "MC"
        text = packet.data.text if packet.data else ""
        display = f"[MC] {sender}: {text}" if text else f"[MC] {sender}"

        for group_id in target_groups:
            try:
                await self._send_to_qq(display, group_id)
            except Exception:
                logger.exception("[Bridge] 发送到 QQ 群 %d 失败", group_id)

    # -- QQ → MC (出站) -------------------------------------------------------

    async def send_to_mc(
        self,
        group_id: int,
        text: str,
        sender_id: str = "",
        sender_name: str = "",
    ) -> None:
        """适配器调用：将 QQ 群消息转发到关联的 MC 服务器。"""
        target_servers = self._router.servers_for_group(group_id)
        if not target_servers:
            logger.debug("[Bridge] group=%d 无对应 MC 路由", group_id)
            return

        for server_id in target_servers:
            packet = MessagePacket(
                type=MessageType.CHAT,
                direction=Direction.QQ2MC,
                source=str(group_id),
                target=server_id,
                data=MessageData(
                    text=text,
                    senderId=sender_id,
                    senderName=sender_name,
                    channelId=str(group_id),
                    raw=text,
                ),
            )
            await self.ws_server.send_to_mc(server_id, packet)
