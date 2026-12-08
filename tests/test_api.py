from __future__ import annotations

import signal
import subprocess
from http import HTTPStatus
from unittest.mock import patch

from airprint_bridge import api


def test_load_queues_parses_tab_file(tmp_path):
    queues_file = tmp_path / "queues"
    queues_file.write_text(
        "Epson_ET2860\tdnssd://EPSON._pdl-datastream._tcp.local/\t🖨️ Epson\tOffice\tEpson-ET-2860.ppd\n"
        "NoDriver\tdnssd://Other._pdl-datastream._tcp.local/\tOther\t\t\n",
        encoding="utf-8",
    )

    queues = api.load_queues(queues_file)
    assert set(queues) == {"Epson_ET2860", "NoDriver"}
    assert queues["Epson_ET2860"]["driver"] == "Epson-ET-2860.ppd"
    assert queues["NoDriver"]["driver"] == ""


def test_trigger_test_page_validates_queue_and_driver(tmp_path):
    queues_file = tmp_path / "queues"
    queues_file.write_text(
        "Epson_ET2860\tdnssd://EPSON._pdl-datastream._tcp.local/\tEpson\tOffice\tEpson-ET-2860.ppd\n"
        "NoDriver\tdnssd://Other._pdl-datastream._tcp.local/\tOther\t\t\n",
        encoding="utf-8",
    )
    test_page = tmp_path / "testprint"
    test_page.write_text("test", encoding="utf-8")

    status, payload = api.trigger_test_page("Missing", queues_file, test_page)
    assert status == HTTPStatus.NOT_FOUND
    assert payload["ok"] is False

    status, payload = api.trigger_test_page("NoDriver", queues_file, test_page)
    assert status == HTTPStatus.CONFLICT
    assert payload["ok"] is False

    completed = subprocess.CompletedProcess(["lp"], 0, stdout="request id is Epson-1", stderr="")
    with patch("airprint_bridge.api.subprocess.run", return_value=completed) as run_mock:
        status, payload = api.trigger_test_page("Epson_ET2860", queues_file, test_page)

    assert status == HTTPStatus.OK
    assert payload == {"ok": True, "queue": "Epson_ET2860"}
    run_mock.assert_called_once()
    assert run_mock.call_args.args[0] == [
        "lp",
        "-d",
        "Epson_ET2860",
        "-t",
        "AirPrint Test Page",
        str(test_page),
    ]


def test_trigger_cancel_jobs_calls_cancel(tmp_path):
    queues_file = tmp_path / "queues"
    queues_file.write_text(
        "Epson_ET2860\tdnssd://EPSON._pdl-datastream._tcp.local/\tEpson\tOffice\tEpson-ET-2860.ppd\n",
        encoding="utf-8",
    )

    status, payload = api.trigger_cancel_jobs("Unknown", queues_file)
    assert status == HTTPStatus.NOT_FOUND
    assert payload["ok"] is False

    completed = subprocess.CompletedProcess(["cancel"], 0, stdout="", stderr="")
    with patch("airprint_bridge.api.subprocess.run", return_value=completed) as run_mock:
        status, payload = api.trigger_cancel_jobs("Epson_ET2860", queues_file)

    assert status == HTTPStatus.OK
    assert payload == {"ok": True, "queue": "Epson_ET2860"}
    assert run_mock.call_args.args[0] == ["cancel", "-a", "Epson_ET2860"]


def test_trigger_refresh_signals_monitor(tmp_path):
    pid_file = tmp_path / "monitor.pid"
    status, payload = api.trigger_refresh(pid_file)
    assert status == HTTPStatus.OK
    assert payload == {"ok": True, "signaled": False}

    pid_file.write_text("4242\n", encoding="utf-8")
    with patch("airprint_bridge.api.os.kill") as kill_mock:
        status, payload = api.trigger_refresh(pid_file)

    assert status == HTTPStatus.OK
    assert payload == {"ok": True, "signaled": True}
    kill_mock.assert_called_once_with(4242, signal.SIGUSR1)
