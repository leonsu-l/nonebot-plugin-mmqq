"""连接注册表：管理 WS 客户端与 serverId 的双向索引。"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from websockets.asyncio.server import ServerConnection

logger = logging.getLogger("MC_QQ_Bridge")


class ConnectionRegistry:
    """维护 serverId <-> WebSocket 连接的双向映射。

    - 一个 serverId 允许多个连接（MC 多实例共享 id 场景）。
    - 所有操作均为同步，假设在同一事件循环内调用（无锁）。
    """

    def __init__(self) -> None:
        self._by_server: dict[str, set[ServerConnection]] = defaultdict(set)
        self._by_conn: dict[ServerConnection, str] = {}

    # -- 注册 / 注销 ----------------------------------------------------------

    def register(self, conn: ServerConnection, server_id: str) -> None:
        self._by_server[server_id].add(conn)
        self._by_conn[conn] = server_id
        logger.info(
            "[Registry] 注册 serverId=%s, 当前连接数=%d",
            server_id,
            len(self._by_server[server_id]),
        )

    def unregister(self, conn: ServerConnection) -> str | None:
        """注销连接并返回其绑定的 serverId（未注册则返回 None）。"""
        server_id = self._by_conn.pop(conn, None)
        if server_id is not None:
            bucket = self._by_server.get(server_id)
            if bucket is not None:
                bucket.discard(conn)
                if not bucket:
                    del self._by_server[server_id]
            logger.info("[Registry] 注销 serverId=%s", server_id)
        return server_id

    # -- 查询 -----------------------------------------------------------------

    def get_server_id(self, conn: ServerConnection) -> str | None:
        return self._by_conn.get(conn)

    def get_connections(self, server_id: str) -> set[ServerConnection]:
        return set(self._by_server.get(server_id, set()))

    def all_server_ids(self) -> set[str]:
        return set(self._by_server.keys())

    # -- 批量发送 (带自动清理) --------------------------------------------------

    async def send_to_server(self, server_id: str, payload: str) -> int:
        """向 serverId 的所有连接发送 payload，返回成功发送数。

        发送失败的连接会被自动注销。
        """
        clients = self.get_connections(server_id)
        if not clients:
            logger.warning("[Registry] 未找到 serverId=%s 的连接", server_id)
            return 0

        success = 0
        failed: list[ServerConnection] = []
        for conn in clients:
            try:
                await conn.send(payload)
                success += 1
            except Exception as exc:
                logger.warning(
                    "[Registry] serverId=%s 发送失败: %s: %s",
                    server_id,
                    type(exc).__name__,
                    exc,
                )
                failed.append(conn)

        for conn in failed:
            self.unregister(conn)

        return success
