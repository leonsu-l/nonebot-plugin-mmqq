"""路由器：基于配置的 serverId ↔ QQ群 N:N 映射。

配置来源为 ``bridge_routes`` 列表，每条格式::

    {"server_id": "250", "qq_group_id": 1015567781, "enabled": true}

路由器在初始化时构建双向索引，提供：
- server → groups  (MC→QQ: 一条 MC 消息该发给哪些QQ群)
- group  → servers (QQ→MC: 一条QQ消息该转发给哪些MC服务器)
"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Sequence

logger = logging.getLogger("MC_QQ_Bridge")


class BridgeRouter:
    """N:N 桥接路由表。"""

    def __init__(self, routes: Sequence[dict[str, Any]]) -> None:
        self._server_to_groups: dict[str, set[int]] = defaultdict(set)
        self._group_to_servers: dict[int, set[str]] = defaultdict(set)
        self._load(routes)

    # -- 构建索引 --------------------------------------------------------------

    def _load(self, routes: Sequence[dict[str, Any]]) -> None:
        for entry in routes:
            if not isinstance(entry, dict):
                continue
            if not entry.get("enabled", True):
                continue
            sid = str(entry.get("server_id", "")).strip()
            try:
                gid = int(entry["qq_group_id"])
            except (KeyError, TypeError, ValueError):
                logger.warning("[Router] 无效路由条目: %s", entry)
                continue
            if not sid:
                logger.warning("[Router] 缺少 server_id: %s", entry)
                continue
            self._server_to_groups[sid].add(gid)
            self._group_to_servers[gid].add(sid)

        logger.info(
            "[Router] 路由加载完毕: %d 个 server, %d 个 group",
            len(self._server_to_groups),
            len(self._group_to_servers),
        )

    # -- 查询 -----------------------------------------------------------------

    def groups_for_server(self, server_id: str) -> set[int]:
        """MC→QQ: 给定 serverId，返回应推送的 QQ 群列表。"""
        return set(self._server_to_groups.get(server_id, set()))

    def servers_for_group(self, group_id: int) -> set[str]:
        """QQ→MC: 给定 QQ 群号，返回应转发的 serverId 列表。"""
        return set(self._group_to_servers.get(group_id, set()))

    def is_monitored_group(self, group_id: int) -> bool:
        """该群是否在任何桥接路由中。"""
        return group_id in self._group_to_servers

    def all_group_ids(self) -> set[int]:
        """返回所有参与路由的群号。"""
        return set(self._group_to_servers.keys())

    def all_server_ids(self) -> set[str]:
        """返回所有参与路由的 serverId。"""
        return set(self._server_to_groups.keys())
