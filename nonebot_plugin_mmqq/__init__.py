import logging

logger = logging.getLogger("MC_QQ_Bridge")
logger.setLevel(logging.INFO)

try:
    import nonebot  # noqa: F401
except ImportError:
    logger.debug("未检测到 NoneBot2 环境，跳过适配器初始化")
else:
    logger.info("检测到 NoneBot2 环境，正在初始化 NoneBot 适配器...")
    try:
        from .adapters import nonebot_adapter  # noqa: F401
    except Exception:
        logger.exception("NoneBot 适配器初始化失败")