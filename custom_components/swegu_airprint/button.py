from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import AirPrintEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]

    for subentry_id, subentry in entry.subentries.items():
        printer = dict(subentry.data)
        async_add_entities(
            [
                AirPrintTestPageButton(coordinator, printer),
                AirPrintCancelJobsButton(coordinator, printer),
                AirPrintRefreshButton(coordinator, printer),
            ],
            config_subentry_id=subentry_id,
        )


class AirPrintTestPageButton(AirPrintEntity, ButtonEntity):
    _attr_name = "Print test page"
    _attr_icon = "mdi:printer-eye"

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "test_page")

    @property
    def available(self) -> bool:
        printer = self.printer
        return (
            super().available
            and bool(printer.get("id"))
            and bool(printer.get("driver"))
            and bool(printer.get("online"))
        )

    async def async_press(self) -> None:
        queue_id = self.printer.get("id")
        if queue_id:
            await self.coordinator.async_print_test_page(queue_id)


class AirPrintCancelJobsButton(AirPrintEntity, ButtonEntity):
    _attr_name = "Cancel all jobs"
    _attr_icon = "mdi:cancel"

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "cancel_jobs")

    @property
    def available(self) -> bool:
        return super().available and bool(self.printer.get("id"))

    async def async_press(self) -> None:
        queue_id = self.printer.get("id")
        if queue_id:
            await self.coordinator.async_cancel_jobs(queue_id)


class AirPrintRefreshButton(AirPrintEntity, ButtonEntity):
    _attr_name = "Refresh status"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_trigger_refresh()
