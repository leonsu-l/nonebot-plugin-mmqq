import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger("MC_QQ_Bridge")


_DEFAULT_SETTINGS: dict[str, Any] = {
	"ws_host": "127.0.0.1",
	"ws_port": 8765,
	"ws_path": "/mc",
	"jwt_secret": "",
	"jwt_algorithm": "HS256",
	"default_mc_server_id": "250",
	"qq_group_id": 1015567781,
	# N:N 桥接路由表 —— 显式声明 server ↔ group 映射
	"bridge_routes": [
		{"server_id": "250", "qq_group_id": 1015567781, "enabled": True},
	],
}

_ENV_MAPPING = {
	"ws_host": "MMQQ_WS_HOST",
	"ws_port": "MMQQ_WS_PORT",
	"ws_path": "MMQQ_WS_PATH",
	"jwt_secret": "MMQQ_JWT_SECRET",
	"jwt_algorithm": "MMQQ_JWT_ALGORITHM",
	"default_mc_server_id": "MMQQ_DEFAULT_MC_SERVER_ID",
	"qq_group_id": "MMQQ_QQ_GROUP_ID",
	"bridge_routes": "MMQQ_BRIDGE_ROUTES",
}

_INT_KEYS = {"ws_port", "qq_group_id"}
_JSON_KEYS = {"bridge_routes"}
_CONFIG_PATH = Path(__file__).with_name("settings.json")


def _read_settings_file() -> dict | None:
	if not _CONFIG_PATH.exists():
		return None

	try:
		with _CONFIG_PATH.open("r", encoding="utf-8") as file:
			loaded = json.load(file)
	except (OSError, json.JSONDecodeError):
		logger.warning("settings.json 读取失败，将回退为默认配置并重建文件")
		return None

	if not isinstance(loaded, dict):
		logger.warning("settings.json 格式非法（非对象），将回退为默认配置并重建文件")
		return None

	return loaded


def _write_settings_file(settings: dict) -> None:
	with _CONFIG_PATH.open("w", encoding="utf-8") as file:
		json.dump(settings, file, ensure_ascii=False, indent=2)


def _to_int(value: Any, default: int) -> int:
	try:
		return int(value)
	except (TypeError, ValueError):
		return default


def _normalize_routes(raw: Any) -> list[dict[str, Any]]:
	"""确保 bridge_routes 是合法列表，每条含必填键。"""
	if not isinstance(raw, list):
		return list(_DEFAULT_SETTINGS["bridge_routes"])
	normalized: list[dict[str, Any]] = []
	for entry in raw:
		if not isinstance(entry, dict):
			continue
		try:
			normalized.append({
				"server_id": str(entry["server_id"]),
				"qq_group_id": int(entry["qq_group_id"]),
				"enabled": bool(entry.get("enabled", True)),
			})
		except (KeyError, TypeError, ValueError):
			logger.warning("bridge_routes 中存在无效条目: %s", entry)
	return normalized or list(_DEFAULT_SETTINGS["bridge_routes"])


def _normalize_settings(config: dict | None) -> dict:
	base = _DEFAULT_SETTINGS.copy()
	if isinstance(config, dict):
		base.update(config)

	base["ws_host"] = str(base.get("ws_host", _DEFAULT_SETTINGS["ws_host"]))
	base["ws_port"] = _to_int(base.get("ws_port"), _DEFAULT_SETTINGS["ws_port"])
	base["ws_path"] = _normalize_ws_path(str(base.get("ws_path", _DEFAULT_SETTINGS["ws_path"])))
	base["jwt_secret"] = str(base.get("jwt_secret", _DEFAULT_SETTINGS["jwt_secret"]))
	base["jwt_algorithm"] = str(base.get("jwt_algorithm", _DEFAULT_SETTINGS["jwt_algorithm"]))
	base["default_mc_server_id"] = str(base.get("default_mc_server_id", _DEFAULT_SETTINGS["default_mc_server_id"]))
	base["qq_group_id"] = _to_int(base.get("qq_group_id"), _DEFAULT_SETTINGS["qq_group_id"])
	base["bridge_routes"] = _normalize_routes(base.get("bridge_routes"))

	return base


def _apply_env_overrides(settings: dict) -> dict:
	updated = settings.copy()

	for key, env_name in _ENV_MAPPING.items():
		env_value = os.getenv(env_name)
		if env_value is None:
			continue

		if key in _INT_KEYS:
			updated[key] = _to_int(env_value, _DEFAULT_SETTINGS[key])
		elif key in _JSON_KEYS:
			try:
				updated[key] = json.loads(env_value)
			except json.JSONDecodeError:
				logger.warning("环境变量 %s 不是合法 JSON，已忽略", env_name)
		else:
			updated[key] = str(env_value)

	if "ws_path" in updated:
		updated["ws_path"] = _normalize_ws_path(str(updated["ws_path"]))

	return updated


def _load_settings() -> dict:
	settings_from_file = _read_settings_file()

	if settings_from_file is None:
		settings_from_file = _normalize_settings(_DEFAULT_SETTINGS)
		_write_settings_file(settings_from_file)
		logger.info("未检测到有效 settings.json，已按默认配置生成文件")

	normalized_file_settings = _normalize_settings(settings_from_file)
	merged_settings = _apply_env_overrides(normalized_file_settings)
	merged_settings = _normalize_settings(merged_settings)

	if merged_settings != normalized_file_settings:
		_write_settings_file(merged_settings)
		logger.info("已将环境变量配置覆盖并写入 settings.json")

	reloaded = _read_settings_file()
	if reloaded is None:
		_write_settings_file(merged_settings)
		reloaded = merged_settings

	return _normalize_settings(reloaded)


def _normalize_ws_path(path: str) -> str:
	value = path.strip() or "/mc"
	if not value.startswith("/"):
		value = f"/{value}"
	return value


_SETTINGS = _load_settings()

WS_HOST: str = str(_SETTINGS["ws_host"])
WS_PORT: int = _to_int(_SETTINGS.get("ws_port"), 8765)
WS_PATH: str = _normalize_ws_path(str(_SETTINGS["ws_path"]))

JWT_SECRET: str = str(_SETTINGS["jwt_secret"])
JWT_ALGORITHM: str = str(_SETTINGS["jwt_algorithm"])

DEFAULT_MC_SERVER_ID: str = str(_SETTINGS["default_mc_server_id"])
QQ_GROUP_ID: int = _to_int(_SETTINGS.get("qq_group_id"), 1015567781)

# N:N 路由表(原始列表)
BRIDGE_ROUTES: list[dict[str, Any]] = _SETTINGS["bridge_routes"]

if not JWT_SECRET:
	logger.warning("MMQQ_JWT_SECRET 未配置，WebSocket 服务将无法通过鉴权初始化")
