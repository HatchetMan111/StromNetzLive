from __future__ import annotations

import json

from stromnetz_live.sources import dwd


def test_parse_warnings_jsonp(raw_dwd):
    assert raw_dwd["total_alerts"] > 0
    assert raw_dwd["by_state"]
    alert = raw_dwd["alerts"][0]
    assert {"state", "state_code", "region_name", "event", "level", "start_unix", "end_unix"} <= set(alert)
    assert alert["start_unix"] and alert["start_unix"] > 1_000_000_000
    assert raw_dwd["stand_unix"] and raw_dwd["stand_unix"] > 1_000_000_000
    assert raw_dwd["max_level"] >= 1
    assert raw_dwd["warning_count"] == sum(1 for a in raw_dwd["alerts"] if a["level"] >= 2)
    assert raw_dwd["severe_count"] == sum(1 for a in raw_dwd["alerts"] if a["level"] >= 3)


def test_parse_warnings_plain_json():
    payload = {
        "time": 1797877685000,
        "copyright": "© DWD",
        "warnings": {
            "1": [
                {
                    "state": "Berlin",
                    "stateShort": "BE",
                    "regionName": "Berlin",
                    "event": "STURM",
                    "headline": "Amtliche WARNUNG vor STURM",
                    "description": "Stürmische Böen",
                    "level": 3,
                    "start": 1797880000000,
                    "end": 1797900000000,
                }
            ]
        },
    }
    parsed = dwd.parse_warnings_text(json.dumps(payload))
    assert parsed["total_alerts"] == 1
    assert parsed["severe_count"] == 1
    assert parsed["alerts"][0]["state_code"] == "BE"
    assert parsed["alerts"][0]["level"] == 3


def test_parse_empty_or_broken_raises():
    import pytest

    with pytest.raises(ValueError):
        dwd.parse_warnings_text("")
    with pytest.raises(ValueError):
        dwd.parse_warnings_text("kaputt")
