"""Adapter für DWD WarnWetter (CC BY 4.0 / GeoNutzV)."""

from __future__ import annotations

import json
from typing import Any

import httpx

DWD_URL = "https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json"


def parse_warnings_payload(data: dict[str, Any]) -> dict[str, Any]:
    alerts: list[dict[str, Any]] = []
    warnings = data.get("warnings") or {}
    by_state: dict[str, dict[str, Any]] = {}
    region_ids = list(warnings.keys()) if isinstance(warnings, dict) else []

    for region_id, items in warnings.items():
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            try:
                level = int(item.get("level") or 0)
            except (TypeError, ValueError):
                level = 0
            start_ms = item.get("start")
            end_ms = item.get("end")
            try:
                start_unix = int(start_ms) // 1000 if start_ms is not None else None
                end_unix = int(end_ms) // 1000 if end_ms is not None else None
            except (TypeError, ValueError):
                start_unix = end_unix = None
            state_name = str(item.get("state") or "Unbekannt")
            state_code = str(item.get("stateShort") or state_name[:2])
            alert = {
                "id": f"{region_id}-{idx}",
                "cell_id": str(region_id),
                "state": state_name,
                "state_code": state_code,
                "region_name": str(item.get("regionName") or ""),
                "event": str(item.get("event") or ""),
                "headline": str(item.get("headline") or item.get("event") or ""),
                "description": str(item.get("description") or "").strip(),
                "instruction": str(item.get("instruction") or "").strip(),
                "level": level,
                "type": item.get("type"),
                "start_unix": start_unix,
                "end_unix": end_unix,
            }
            alerts.append(alert)
            entry = by_state.setdefault(
                state_code,
                {
                    "code": state_code,
                    "name": state_name,
                    "count": 0,
                    "max_level": 0,
                    "top_event": alert["event"],
                    "headlines": [],
                },
            )
            entry["count"] += 1
            if level > entry["max_level"]:
                entry["max_level"] = level
                entry["top_event"] = alert["event"]
            if alert["headline"] and alert["headline"] not in entry["headlines"]:
                entry["headlines"].append(alert["headline"])

    alerts.sort(key=lambda a: (-a["level"], a["start_unix"] or 0, a["region_name"]))
    state_list = sorted(
        by_state.values(), key=lambda s: (-s["max_level"], -s["count"], s["name"])
    )
    for state in state_list:
        state["headlines"] = state["headlines"][:5]

    time_ms = data.get("time")
    try:
        stand_unix = int(time_ms) // 1000 if time_ms is not None else None
    except (TypeError, ValueError):
        stand_unix = None

    return {
        "stand_unix": stand_unix,
        "copyright": str(data.get("copyright") or "© Deutscher Wetterdienst (DWD)"),
        "total_regions": len(region_ids),
        "total_alerts": len(alerts),
        "warning_count": sum(1 for a in alerts if a["level"] >= 2),
        "severe_count": sum(1 for a in alerts if a["level"] >= 3),
        "max_level": max((a["level"] for a in alerts), default=0),
        "by_state": state_list,
        "alerts": alerts,
        "source": "DWD WarnWetter (CC BY 4.0 / GeoNutzV)",
    }


def parse_warnings_text(text: str) -> dict[str, Any]:
    raw = (text or "").lstrip("\ufeff").strip()
    if not raw:
        raise ValueError("DWD warnings.json: leere Antwort")
    if raw.startswith("{"):
        data = json.loads(raw)
    else:
        start = raw.find("(")
        end = raw.rfind(")")
        if start < 0 or end <= start:
            raise ValueError("DWD warnings.json: unerwartetes Format")
        data = json.loads(raw[start + 1 : end])
    return parse_warnings_payload(data)


async def fetch_dwd(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    response = await client.get(DWD_URL)
    if response.status_code >= 400:
        raise RuntimeError(f"DWD warnings.json lieferte HTTP {response.status_code}")
    return parse_warnings_text(response.text)
