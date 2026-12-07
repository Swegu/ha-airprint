from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp
from aiohasupervisor.models import AddonsOptions
from homeassistant.components.hassio import get_supervisor_client
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)


class AirPrintCoordinator(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, host: str, port: int) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
        )
        self._base_url = f"http://{host}:{port}"
        self._url = f"{self._base_url}/status.json"
        self._session = async_get_clientsession(hass)
        self.slug: str | None = None
        self.discovered: list[str] = []

    async def _async_update_data(self) -> dict:
        try:
            async with self._session.get(
                self._url, timeout=aiohttp.ClientTimeout(total=15)
            ) as response:
                response.raise_for_status()
                data = await response.json(content_type=None)
        except Exception as err:
            raise UpdateFailed(f"Cannot reach the AirPrint add-on: {err}") from err

        self.slug = data.get("slug") or self.slug
        self.discovered = data.get("discovered", [])

        return {printer["device"]: printer for printer in data.get("printers", [])}

    async def _post_addon(self, path: str) -> dict:
        async with self._session.post(
            f"{self._base_url}/{path.lstrip('/')}",
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            response.raise_for_status()
            return await response.json(content_type=None)

    async def async_print_test_page(self, queue_id: str) -> None:
        await self._post_addon(f"printers/{queue_id}/test-page")
        await self.async_request_refresh()

    async def async_cancel_jobs(self, queue_id: str) -> None:
        await self._post_addon(f"printers/{queue_id}/cancel-jobs")
        await self.async_request_refresh()

    async def async_trigger_refresh(self) -> None:
        await self._post_addon("refresh")
        await self.async_request_refresh()

    def _supervisor_client(self):
        if "hassio" not in self.hass.config.components:
            raise RuntimeError("Not running under the Home Assistant Supervisor")
        try:
            return get_supervisor_client(self.hass)
        except KeyError as err:
            raise RuntimeError("Not running under the Home Assistant Supervisor") from err

    async def async_get_options(self) -> dict:
        if not self.slug:
            return {}
        info = await self._supervisor_client().addons.addon_info(self.slug)
        return dict(info.options) if info.options else {}

    async def async_get_printers(self) -> list[dict]:
        return (await self.async_get_options()).get("printers", [])

    async def async_save_printers(self, printers: list[dict]) -> None:
        if not self.slug:
            raise RuntimeError("The AirPrint add-on was not found")

        client = self._supervisor_client()
        options = await self.async_get_options()
        options["printers"] = printers

        await client.addons.set_addon_options(self.slug, AddonsOptions(config=options))
        await client.addons.restart_addon(self.slug)
