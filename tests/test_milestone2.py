from __future__ import annotations

import asyncio
import types
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant

from custom_components.airprint_bridge.button import (
    AirPrintCancelJobsButton,
    AirPrintRefreshButton,
    AirPrintTestPageButton,
)
from custom_components.airprint_bridge.const import DOMAIN
from custom_components.airprint_bridge.coordinator import AirPrintCoordinator
from custom_components.airprint_bridge.sensor import (
    AirPrintSupply,
    AirPrintToner,
)
from custom_components.airprint_bridge.sensor import (
    async_setup_entry as async_setup_sensors,
)


class _FakePostResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def raise_for_status(self) -> None:
        return None

    async def json(self, content_type=None) -> dict:
        return self._payload


def test_multi_cartridge_supplies_and_dynamic_discovery():
    device = "dnssd://EPSON_ET-2860._pdl-datastream._tcp.local/"
    printer_cfg = {"device": device, "name": "Epson ET-2860", "icon": "🖨️"}

    listeners = []
    coordinator = types.SimpleNamespace(
        data={device: {"online": False, "supplies": []}},
        async_add_listener=lambda cb: (listeners.append(cb), lambda: listeners.remove(cb))[1],
    )

    hass = HomeAssistant()
    hass.data[DOMAIN] = {"entry-1": coordinator}
    entry = types.SimpleNamespace(
        entry_id="entry-1",
        subentries={"sub-1": types.SimpleNamespace(data=printer_cfg)},
        async_on_unload=lambda unsub: None,
    )

    added: list = []

    def add_entities(entities, config_subentry_id=None):
        added.extend(entities)

    asyncio.run(async_setup_sensors(hass, entry, add_entities))
    # Initially only the 4 base sensors (Status, Queue, Toner, Pages)
    assert len(added) == 4
    assert not any(isinstance(ent, AirPrintSupply) for ent in added)

    # Printer comes online with CMYK ink tanks
    coordinator.data[device] = {
        "online": True,
        "toner": 80,
        "supply": "Black Ink",
        "supplies": [
            {"id": "1", "name": "Black Ink", "level": 80, "type": "ink_tank"},
            {"id": "2", "name": "Cyan Ink", "level": 65, "type": "ink_tank"},
            {"id": "3", "name": "Magenta Ink", "level": 50, "type": "ink_tank"},
            {"id": "4", "name": "Yellow Ink", "level": 90, "type": "ink_tank"},
        ],
    }

    for cb in listeners:
        cb()

    supply_entities = [ent for ent in added if isinstance(ent, AirPrintSupply)]
    assert len(supply_entities) == 4
    assert {ent._attr_name: ent.native_value for ent in supply_entities} == {
        "Black Ink": 80,
        "Cyan Ink": 65,
        "Magenta Ink": 50,
        "Yellow Ink": 90,
    }
    assert supply_entities[0].extra_state_attributes == {
        "cartridge": "Black Ink",
        "supply_type": "ink_tank",
    }

    # Single-cartridge AirPrintToner hides itself when multiple supplies exist
    toner_entity = next(ent for ent in added if isinstance(ent, AirPrintToner))
    assert toner_entity.available is False

    # Running listener again does not duplicate entities
    for cb in listeners:
        cb()
    assert len([ent for ent in added if isinstance(ent, AirPrintSupply)]) == 4


def test_buttons_availability_and_press():
    device = "dnssd://EPSON_ET-2860._pdl-datastream._tcp.local/"
    printer_cfg = {"device": device, "name": "Epson ET-2860", "icon": "🖨️"}

    coordinator = types.SimpleNamespace(
        data={
            device: {
                "id": "Epson_ET-2860",
                "driver": "Epson-ET-2860_Series-epson-escpr-en.ppd",
                "online": True,
            }
        },
        async_print_test_page=AsyncMock(),
        async_cancel_jobs=AsyncMock(),
        async_trigger_refresh=AsyncMock(),
    )

    test_btn = AirPrintTestPageButton(coordinator, printer_cfg)
    cancel_btn = AirPrintCancelJobsButton(coordinator, printer_cfg)
    refresh_btn = AirPrintRefreshButton(coordinator, printer_cfg)

    assert test_btn.available is True
    assert cancel_btn.available is True
    assert refresh_btn.available is True

    asyncio.run(test_btn.async_press())
    asyncio.run(cancel_btn.async_press())
    asyncio.run(refresh_btn.async_press())

    coordinator.async_print_test_page.assert_awaited_once_with("Epson_ET-2860")
    coordinator.async_cancel_jobs.assert_awaited_once_with("Epson_ET-2860")
    coordinator.async_trigger_refresh.assert_awaited_once()

    # Test page button becomes unavailable when printer has no driver
    coordinator.data[device]["driver"] = ""
    assert test_btn.available is False


def test_coordinator_control_posts():
    hass = HomeAssistant()
    session = MagicMock()
    session.post.return_value = _FakePostResponse({"ok": True})

    with patch(
        "custom_components.airprint_bridge.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = AirPrintCoordinator(hass, "10.0.0.5", 8099)

    coordinator.async_request_refresh = AsyncMock()

    asyncio.run(coordinator.async_print_test_page("Epson_ET-2860"))
    asyncio.run(coordinator.async_cancel_jobs("Epson_ET-2860"))
    asyncio.run(coordinator.async_trigger_refresh())

    posted_urls = [call.args[0] for call in session.post.call_args_list]
    assert posted_urls == [
        "http://10.0.0.5:8099/printers/Epson_ET-2860/test-page",
        "http://10.0.0.5:8099/printers/Epson_ET-2860/cancel-jobs",
        "http://10.0.0.5:8099/refresh",
    ]
    assert coordinator.async_request_refresh.await_count == 3


def test_confirm_step_refreshes_discovered_printers():
    from custom_components.airprint_bridge.config_flow import AirPrintConfigFlow

    flow = AirPrintConfigFlow()
    flow._host = "127.0.0.1"
    flow._port = 8199
    flow._discovered = []
    flow._async_status = AsyncMock(
        return_value={
            "discovered": [
                {
                    "device": "dnssd://EPSON_ET-2860._ipp._tcp.local/",
                    "name": "EPSON ET-2860 Series",
                    "address": "192.168.1.50",
                    "driver": "Epson-ET-2860_Series-epson-escpr-en.ppd",
                }
            ]
        }
    )
    flow.add_suggested_values_to_schema = lambda schema, values: (schema, values)
    flow.async_show_form = MagicMock(return_value={"type": "form"})

    asyncio.run(flow.async_step_confirm())

    assert len(flow._discovered) == 1
    assert flow._discovered[0]["name"] == "EPSON ET-2860 Series"
    placeholders = flow.async_show_form.call_args.kwargs["description_placeholders"]
    assert "EPSON ET-2860 Series (192.168.1.50)" in placeholders["found"]
