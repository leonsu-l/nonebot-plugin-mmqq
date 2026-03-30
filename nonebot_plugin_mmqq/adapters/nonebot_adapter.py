"""NoneBot2 适配器：监听 QQ 群消息并转发到 MC，同时提供 QQ 发送回调。"""

import asyncio
from contextlib import suppress

from nonebot import get_bot, get_driver, on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent
from nonebot.log import logger

from ..config import settings
from ..core.bridge_manager import MCBridgeManager
from ..core.routing import BridgeRouter

# ---------------------------------------------------------------------------
# 路由 & 桥接实例
# ---------------------------------------------------------------------------

router = BridgeRouter(settings.BRIDGE_ROUTES)


async def _send_to_qq(text: str, group_id: int) -> None:
    """适配器回调：通过 NoneBot2 发送群消息。"""
    bot = get_bot()
    await bot.send_group_msg(group_id=group_id, message=text)


bridge_manager = MCBridgeManager(
    send_to_qq=_send_to_qq,
    router=router,
    ws_host=settings.WS_HOST,
    ws_port=settings.WS_PORT,
    ws_path=settings.WS_PATH,
    jwt_secret=settings.JWT_SECRET,
    jwt_algorithm=settings.JWT_ALGORITHM,
)

# ---------------------------------------------------------------------------
# 生命周期
# ---------------------------------------------------------------------------

_ws_task: asyncio.Task | None = None


def _on_ws_task_done(task: asyncio.Task) -> None:
    with suppress(asyncio.CancelledError):
        exc = task.exception()
        if exc is not None:
            logger.exception("WebSocket 服务任务异常退出: %s", exc)


driver = get_driver()


@driver.on_startup
async def _start() -> None:
    global _ws_task
    _ws_task = asyncio.create_task(bridge_manager.start(), name="mmqq-ws-server")
    _ws_task.add_done_callback(_on_ws_task_done)


@driver.on_shutdown
async def _stop() -> None:
    global _ws_task
    if _ws_task and not _ws_task.done():
        _ws_task.cancel()
        with suppress(asyncio.CancelledError):
            await _ws_task

# ---------------------------------------------------------------------------
# QQ 群消息监听
# ---------------------------------------------------------------------------

mc_listener = on_message()


@mc_listener.handle()
async def handle_qq_msg(bot: Bot, event: GroupMessageEvent) -> None:
    if not router.is_monitored_group(event.group_id):
        return

    await bridge_manager.send_to_mc(
        group_id=event.group_id,
        text=event.raw_message,
        sender_id=str(event.user_id),
        sender_name=event.sender.nickname or "",
    )