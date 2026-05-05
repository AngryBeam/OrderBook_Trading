import json
from pathlib import Path

from orderbook_trading.apps.paper_run_watchdog import check_run


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def test_paper_check_run_marks_completed_run_without_alerts(tmp_path: Path) -> None:
    record_dir = tmp_path / "ETH"
    record_dir.mkdir(parents=True)
    _write_json(
        tmp_path / "manifest.json",
        {
            "symbols": [
                {
                    "coin": "ETH",
                    "record_dir": str(record_dir),
                }
            ]
        },
    )
    _write_json(
        tmp_path / "health.json",
        {
            "status": "stopped",
            "symbols": {
                "ETH": {
                    "fills": 10,
                }
            },
        },
    )
    _write_json(tmp_path / "summary.json", {"results": []})
    (tmp_path / "paper.pid").write_text("999999\n", encoding="utf-8")

    result = check_run(tmp_path, health_stale_seconds=180, data_stale_seconds=300)

    assert result.status == "complete"
    assert result.alerts == []
    assert result.payload["completed_normally"] is True


def test_paper_check_run_alerts_when_process_stops_without_summary(tmp_path: Path) -> None:
    record_dir = tmp_path / "ETH"
    record_dir.mkdir(parents=True)
    _write_json(
        tmp_path / "manifest.json",
        {
            "symbols": [
                {
                    "coin": "ETH",
                    "record_dir": str(record_dir),
                }
            ]
        },
    )
    _write_json(
        tmp_path / "health.json",
        {
            "status": "running",
            "symbols": {
                "ETH": {
                    "fills": 1,
                }
            },
        },
    )
    (tmp_path / "paper.pid").write_text("999999\n", encoding="utf-8")

    result = check_run(tmp_path, health_stale_seconds=180, data_stale_seconds=300)

    assert result.status == "alert"
    assert "process_not_running" in result.alerts
    assert result.payload["completed_normally"] is False
