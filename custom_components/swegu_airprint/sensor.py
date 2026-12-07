from __future__ import annotations

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import AirPrintEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    added_supplies: set[tuple[str, str]] = set()

    for subentry_id, subentry in entry.subentries.items():
        printer = dict(subentry.data)
        async_add_entities(
            [
                AirPrintStatus(coordinator, printer),
                AirPrintJobs(coordinator, printer),
                AirPrintToner(coordinator, printer),
                AirPrintPages(coordinator, printer),
            ],
            config_subentry_id=subentry_id,
        )

    @callback
    def _async_add_supplies() -> None:
        for subentry_id, subentry in entry.subentries.items():
            printer = dict(subentry.data)
            state = coordinator.data.get(printer["device"], {})
            supplies = state.get("supplies") or []
            if len(supplies) <= 1:
                continue

            new_entities: list[SensorEntity] = []
            for supply in supplies:
                supply_id = str(supply.get("id", ""))
                if not supply_id or (subentry_id, supply_id) in added_supplies:
                    continue
                added_supplies.add((subentry_id, supply_id))
                new_entities.append(AirPrintSupply(coordinator, printer, supply))

            if new_entities:
                async_add_entities(new_entities, config_subentry_id=subentry_id)

    _async_add_supplies()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_supplies))


class AirPrintStatus(AirPrintEntity, SensorEntity):
    _attr_name = "Status"
    _attr_icon = "mdi:printer-check"

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "status")

    @property
    def native_value(self) -> str:
        printer = self.printer

        if not printer.get("driver"):
            return "No driver"

        if not printer.get("online"):
            return "Offline"

        reasons = printer.get("reasons") or []
        if reasons:
            return ", ".join(reasons)

        if printer.get("problem"):
            return "Not accepting jobs"

        if printer.get("jobs"):
            return "Printing"

        return "Ready"


class AirPrintJobs(AirPrintEntity, SensorEntity):
    _attr_name = "Queue"
    _attr_icon = "mdi:tray-full"
    _attr_native_unit_of_measurement = "jobs"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "jobs")

    @property
    def native_value(self) -> int:
        return int(self.printer.get("jobs", 0))


class AirPrintToner(AirPrintEntity, SensorEntity):
    _attr_name = "Toner"
    _attr_icon = "mdi:water-percent"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "toner")

    @property
    def available(self) -> bool:
        supplies = self.printer.get("supplies") or []
        if len(supplies) > 1:
            return False
        return super().available and self.printer.get("toner") is not None

    @property
    def native_value(self) -> int | None:
        return self.printer.get("toner")

    @property
    def extra_state_attributes(self) -> dict:
        return {"cartridge": self.printer.get("supply", "")}


class AirPrintSupply(AirPrintEntity, SensorEntity):
    _attr_icon = "mdi:water-percent"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, printer: dict, supply: dict) -> None:
        self._supply_id = str(supply["id"])
        self._attr_name = str(supply.get("name") or f"Supply {self._supply_id}")
        super().__init__(coordinator, printer, f"supply_{self._supply_id}")

    @property
    def _supply(self) -> dict | None:
        for item in self.printer.get("supplies") or []:
            if str(item.get("id", "")) == self._supply_id:
                return item
        return None

    @property
    def available(self) -> bool:
        supply = self._supply
        return super().available and supply is not None and supply.get("level") is not None

    @property
    def native_value(self) -> int | None:
        supply = self._supply
        return supply.get("level") if supply else None

    @property
    def extra_state_attributes(self) -> dict:
        supply = self._supply or {}
        return {
            "cartridge": supply.get("name", ""),
            "supply_type": supply.get("type", "supply"),
        }


class AirPrintPages(AirPrintEntity, SensorEntity):
    _attr_name = "Printed"
    _attr_icon = "mdi:counter"
    _attr_native_unit_of_measurement = "pages"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "pages")

    @property
    def available(self) -> bool:
        return super().available and self.printer.get("pages") is not None

    @property
    def native_value(self) -> int | None:
        return self.printer.get("pages")
