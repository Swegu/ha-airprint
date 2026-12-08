from __future__ import annotations

import types

from custom_components.airprint_bridge.binary_sensor import (
    AirPrintOnline,
    AirPrintProblem,
)
from custom_components.airprint_bridge.const import device_id, device_name, label
from custom_components.airprint_bridge.sensor import (
    AirPrintJobs,
    AirPrintPages,
    AirPrintStatus,
    AirPrintToner,
)


def _coordinator(printer_state: dict) -> types.SimpleNamespace:
    return types.SimpleNamespace(data={"dnssd://Office._pdl-datastream._tcp.local/": printer_state})


def test_const_helpers():
    uri = "dnssd://Canon%20MF4800._pdl-datastream._tcp.local/"
    assert device_id(uri) == "dnssd_Canon_20MF4800__pdl-datastream__tcp_local"
    assert device_name(uri) == "Canon%20MF4800"
    assert device_name("socket://192.168.1.50:9100") == "192.168.1.50:9100"
    assert label({"icon": "🖨️", "name": "Office"}) == "🖨️ Office"
    assert label({"name": "Office"}) == "Office"


def test_sensor_and_binary_sensor_states():
    printer_cfg = {
        "device": "dnssd://Office._pdl-datastream._tcp.local/",
        "name": "Office",
        "icon": "🖨️",
    }

    ready_coord = _coordinator(
        {
            "driver": "drv:///sample.drv/generic.ppd",
            "online": True,
            "problem": False,
            "jobs": 0,
            "toner": 75,
            "supply": "Black Toner",
            "pages": 1234,
            "reasons": [],
        }
    )

    assert AirPrintStatus(ready_coord, printer_cfg).native_value == "Ready"
    assert AirPrintJobs(ready_coord, printer_cfg).native_value == 0
    toner = AirPrintToner(ready_coord, printer_cfg)
    assert toner.available is True
    assert toner.native_value == 75
    assert toner.extra_state_attributes == {"cartridge": "Black Toner"}
    pages = AirPrintPages(ready_coord, printer_cfg)
    assert pages.available is True
    assert pages.native_value == 1234
    assert AirPrintOnline(ready_coord, printer_cfg).is_on is True
    assert AirPrintProblem(ready_coord, printer_cfg).is_on is False

    problem_coord = _coordinator(
        {
            "driver": "",
            "online": True,
            "problem": False,
            "jobs": 2,
            "reasons": ["Out of paper"],
        }
    )
    assert AirPrintStatus(problem_coord, printer_cfg).native_value == "No driver"
    problem = AirPrintProblem(problem_coord, printer_cfg)
    assert problem.is_on is True
    assert problem.extra_state_attributes == {
        "reason": "No driver, Out of paper",
        "reasons": ["No driver", "Out of paper"],
    }


def test_zeroconf_service_type_is_rfc6763_valid():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    manifest = json.loads((root / "custom_components/airprint_bridge/manifest.json").read_text())
    run_sh = (root / "airprint_bridge/run.sh").read_text()

    for service in manifest["zeroconf"]:
        assert service.startswith("_") and service.endswith("._tcp.local.")
        service_name = service.removeprefix("_").removesuffix("._tcp.local.")
        assert len(service_name) <= 15, f"mDNS service name '{service_name}' exceeds RFC 6763 15-char limit"
        assert f"_{service_name}._tcp" in run_sh
