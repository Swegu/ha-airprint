from __future__ import annotations

import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ensure_module(name: str) -> types.ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    if "." in name:
        parent_name, attr = name.rsplit(".", 1)
        parent = _ensure_module(parent_name)
        setattr(parent, attr, mod)
    return mod


def _install_stubs() -> None:
    # aiohasupervisor.models
    aiohasupervisor_models = _ensure_module("aiohasupervisor.models")

    @dataclass
    class AddonsOptions:
        config: dict[str, Any]

    aiohasupervisor_models.AddonsOptions = AddonsOptions

    # aiohttp
    aiohttp_mod = _ensure_module("aiohttp")

    class ClientError(Exception):
        pass

    class ClientTimeout:
        def __init__(self, total: float | None = None) -> None:
            self.total = total

    aiohttp_mod.ClientError = ClientError
    aiohttp_mod.ClientTimeout = ClientTimeout

    # voluptuous
    vol_mod = _ensure_module("voluptuous")
    vol_mod.Schema = lambda schema: schema
    vol_mod.Optional = lambda key, default=None: key
    vol_mod.Required = lambda key, default=None: key

    # homeassistant.core
    ha_core = _ensure_module("homeassistant.core")

    class HomeAssistant:
        def __init__(self, components: set[str] | None = None) -> None:
            self.config = types.SimpleNamespace(
                components=set(components) if components is not None else {"hassio"}
            )
            self.data: dict[str, Any] = {}

    ha_core.HomeAssistant = HomeAssistant
    ha_core.callback = lambda fn: fn

    # homeassistant.const
    ha_const = _ensure_module("homeassistant.const")
    ha_const.CONF_HOST = "host"
    ha_const.CONF_PORT = "port"
    ha_const.PERCENTAGE = "%"

    class EntityCategory:
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    class Platform:
        BINARY_SENSOR = "binary_sensor"
        BUTTON = "button"
        SENSOR = "sensor"

    ha_const.EntityCategory = EntityCategory
    ha_const.Platform = Platform

    # homeassistant.exceptions
    ha_exc = _ensure_module("homeassistant.exceptions")

    class ConfigEntryNotReady(Exception):
        pass

    ha_exc.ConfigEntryNotReady = ConfigEntryNotReady

    # homeassistant.config_entries
    ha_ce = _ensure_module("homeassistant.config_entries")

    class ConfigFlow:
        def __init_subclass__(cls, **kwargs) -> None:
            super().__init_subclass__()

    ha_ce.ConfigFlow = ConfigFlow
    for cls_name in (
        "ConfigEntry",
        "ConfigFlowResult",
        "ConfigSubentry",
        "ConfigSubentryData",
        "ConfigSubentryFlow",
        "SubentryFlowResult",
    ):
        setattr(ha_ce, cls_name, type(cls_name, (), {}))

    # homeassistant.components.hassio
    ha_hassio = _ensure_module("homeassistant.components.hassio")
    ha_hassio.get_supervisor_client = MagicMock()

    # homeassistant.helpers.aiohttp_client
    ha_http = _ensure_module("homeassistant.helpers.aiohttp_client")
    ha_http.async_get_clientsession = MagicMock()

    # homeassistant.helpers.device_registry
    ha_dr = _ensure_module("homeassistant.helpers.device_registry")

    class DeviceInfo(dict):
        pass

    ha_dr.DeviceInfo = DeviceInfo

    # homeassistant.helpers.entity_platform
    ha_ep = _ensure_module("homeassistant.helpers.entity_platform")
    ha_ep.AddEntitiesCallback = Any

    # homeassistant.helpers.issue_registry
    ha_ir = _ensure_module("homeassistant.helpers.issue_registry")
    ha_ir.IssueSeverity = types.SimpleNamespace(ERROR="error", WARNING="warning")
    ha_ir.async_create_issue = MagicMock()
    ha_ir.async_delete_issue = MagicMock()

    # homeassistant.helpers.selector
    ha_sel = _ensure_module("homeassistant.helpers.selector")
    for cls_name in (
        "SelectOptionDict",
        "SelectSelector",
        "SelectSelectorConfig",
        "SelectSelectorMode",
        "TextSelector",
        "TextSelectorConfig",
        "TextSelectorType",
    ):
        setattr(ha_sel, cls_name, MagicMock())

    # homeassistant.helpers.service_info.zeroconf
    ha_zc = _ensure_module("homeassistant.helpers.service_info.zeroconf")
    ha_zc.ZeroconfServiceInfo = type("ZeroconfServiceInfo", (), {})

    # homeassistant.helpers.update_coordinator
    ha_uc = _ensure_module("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        __class_getitem__ = classmethod(lambda cls, item: cls)

        def __init__(self, hass, logger, *, name: str, update_interval=None) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data: dict[str, Any] = {}
            self._listeners: list[Any] = []

        def async_add_listener(self, update_callback):
            self._listeners.append(update_callback)
            return lambda: self._listeners.remove(update_callback)

        async def async_request_refresh(self) -> None:
            return None

    class CoordinatorEntity:
        __class_getitem__ = classmethod(lambda cls, item: cls)

        def __init__(self, coordinator) -> None:
            self.coordinator = coordinator

        @property
        def available(self) -> bool:
            return True

    ha_uc.UpdateFailed = UpdateFailed
    ha_uc.DataUpdateCoordinator = DataUpdateCoordinator
    ha_uc.CoordinatorEntity = CoordinatorEntity

    # homeassistant.components.button
    ha_btn = _ensure_module("homeassistant.components.button")
    ha_btn.ButtonEntity = type("ButtonEntity", (), {})

    # homeassistant.components.sensor
    ha_sensor = _ensure_module("homeassistant.components.sensor")
    ha_sensor.SensorEntity = type("SensorEntity", (), {})
    ha_sensor.SensorStateClass = types.SimpleNamespace(
        MEASUREMENT="measurement", TOTAL_INCREASING="total_increasing"
    )

    # homeassistant.components.binary_sensor
    ha_bs = _ensure_module("homeassistant.components.binary_sensor")
    ha_bs.BinarySensorEntity = type("BinarySensorEntity", (), {})
    ha_bs.BinarySensorDeviceClass = types.SimpleNamespace(
        CONNECTIVITY="connectivity", PROBLEM="problem"
    )


_install_stubs()
