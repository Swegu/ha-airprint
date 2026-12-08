from __future__ import annotations

import asyncio
import types
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohasupervisor.models import AddonsOptions
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.airprint_bridge.coordinator import AirPrintCoordinator


class _FakeResponse:
    def __init__(self, payload: dict, status_error: Exception | None = None) -> None:
        self._payload = payload
        self._status_error = status_error

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def raise_for_status(self) -> None:
        if self._status_error:
            raise self._status_error

    async def json(self, content_type=None) -> dict:
        return self._payload


def _make_coordinator(hass: HomeAssistant, session: MagicMock | None = None) -> AirPrintCoordinator:
    session = session or MagicMock()
    with patch(
        "custom_components.airprint_bridge.coordinator.async_get_clientsession",
        return_value=session,
    ):
        return AirPrintCoordinator(hass, "127.0.0.1", 8099)


def test_update_data_parses_status_json():
    hass = HomeAssistant()
    session = MagicMock()
    session.get.return_value = _FakeResponse(
        {
            "slug": "0f9301c3_airprint",
            "discovered": [{"device": "dnssd://New._pdl-datastream._tcp.local/", "name": "New"}],
            "printers": [
                {
                    "id": "office",
                    "device": "dnssd://Office._pdl-datastream._tcp.local/",
                    "online": True,
                }
            ],
        }
    )

    coordinator = _make_coordinator(hass, session)
    result = asyncio.run(coordinator._async_update_data())

    assert coordinator.slug == "0f9301c3_airprint"
    assert len(coordinator.discovered) == 1
    assert "dnssd://Office._pdl-datastream._tcp.local/" in result


def test_update_data_raises_update_failed_on_error():
    hass = HomeAssistant()
    session = MagicMock()
    session.get.return_value = _FakeResponse({}, status_error=RuntimeError("boom"))

    coordinator = _make_coordinator(hass, session)
    with pytest.raises(UpdateFailed):
        asyncio.run(coordinator._async_update_data())


def test_get_options_and_save_printers_use_supervisor_client():
    hass = HomeAssistant(components={"hassio"})
    coordinator = _make_coordinator(hass)
    coordinator.slug = "0f9301c3_airprint"

    addons = types.SimpleNamespace(
        addon_info=AsyncMock(
            return_value=types.SimpleNamespace(
                options={"printers": [{"name": "Old"}], "other_option": True}
            )
        ),
        set_addon_options=AsyncMock(),
        restart_addon=AsyncMock(),
    )
    client = types.SimpleNamespace(addons=addons)

    with patch(
        "custom_components.airprint_bridge.coordinator.get_supervisor_client",
        return_value=client,
    ) as get_client:
        options = asyncio.run(coordinator.async_get_options())
        assert options == {"printers": [{"name": "Old"}], "other_option": True}

        new_printers = [{"name": "Canon", "device": "dnssd://Canon._pdl-datastream._tcp.local/"}]
        asyncio.run(coordinator.async_save_printers(new_printers))

    assert get_client.called
    addons.addon_info.assert_awaited_with("0f9301c3_airprint")
    addons.set_addon_options.assert_awaited_once_with(
        "0f9301c3_airprint",
        AddonsOptions(config={"printers": new_printers, "other_option": True}),
    )
    addons.restart_addon.assert_awaited_once_with("0f9301c3_airprint")


def test_get_options_without_slug_returns_empty_dict():
    hass = HomeAssistant(components={"hassio"})
    coordinator = _make_coordinator(hass)
    coordinator.slug = None

    assert asyncio.run(coordinator.async_get_options()) == {}


def test_save_printers_without_slug_raises():
    hass = HomeAssistant(components={"hassio"})
    coordinator = _make_coordinator(hass)
    coordinator.slug = None

    with pytest.raises(RuntimeError, match="not found"):
        asyncio.run(coordinator.async_save_printers([]))


def test_supervisor_client_requires_hassio_component():
    hass = HomeAssistant(components=set())
    coordinator = _make_coordinator(hass)
    coordinator.slug = "0f9301c3_airprint"

    with pytest.raises(RuntimeError, match="Not running under the Home Assistant Supervisor"):
        asyncio.run(coordinator.async_get_options())


def test_supervisor_client_handles_missing_env_key_error():
    hass = HomeAssistant(components={"hassio"})
    coordinator = _make_coordinator(hass)
    coordinator.slug = "0f9301c3_airprint"

    with (
        patch(
            "custom_components.airprint_bridge.coordinator.get_supervisor_client",
            side_effect=KeyError("SUPERVISOR"),
        ),
        pytest.raises(RuntimeError, match="Not running under the Home Assistant Supervisor"),
    ):
        asyncio.run(coordinator.async_get_options())
