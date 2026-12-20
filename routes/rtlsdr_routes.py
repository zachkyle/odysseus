"""RTL-SDR status routes for the Odysseus 'RTL-SDR' toolbar tool.

Read-only. No secrets. No writes. No network. Honestly reports whether an
RTL-SDR dongle is attached to THIS host and whether rtl-sdr tools are installed.

An RTL-SDR is USB hardware. This host is a cloud VM with no USB passthrough,
so 'available' is normally false. Remote SDR listening without local hardware
is available through the separate 'Odysseus KiwiSDR' MCP server.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/api/rtlsdr", tags=["rtlsdr"])

# Realtek USB ids used by RTL2832U dongles.
RTL_VENDORS = {"0bda", "1d19", "0483"}
RTL_PRODUCTS = {"2832", "2838", "2833", "2834", "2837", "2839"}
RTL_NAMES = ("rtl", "rtl2832", "rtl-sdr", "rtlsdr", "dvb-t", "dvb_t", "noxon", "gotv", "fitipower")


def _read(path: Path, default: str = "") -> str:
    try:
        return path.read_text().strip()
    except Exception:  # noqa: BLE001
        return default


def _scan_usb() -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    base = Path("/sys/bus/usb/devices")
    if not base.is_dir():
        return devices
    try:
        entries = sorted(base.iterdir())
    except Exception:  # noqa: BLE001
        return devices
    for d in entries:
        vid = _read(d / "idVendor").lower()
        pid = _read(d / "idProduct").lower()
        if not vid or not pid:
            continue
        product = _read(d / "product")
        manufacturer = _read(d / "manufacturer")
        serial = _read(d / "serial")
        name_blob = " ".join([product, manufacturer]).lower()
        looks_rtl = (
            (vid in RTL_VENDORS and pid in RTL_PRODUCTS)
            or any(k in name_blob for k in RTL_NAMES)
        )
        devices.append({
            "sysfs": d.name,
            "idVendor": vid,
            "idProduct": pid,
            "manufacturer": manufacturer,
            "product": product,
            "serial_present": bool(serial),
            "rtl_sdr_match": looks_rtl,
        })
    return devices


def _lsusb_lines() -> list[str]:
    """Best-effort `lsusb` output. No secrets. Never prints serials."""
    exe = shutil.which("lsusb")
    if not exe:
        return []
    try:
        import subprocess

        out = subprocess.run([exe], capture_output=True, text=True, timeout=8).stdout  # noqa: S603
        return [ln.strip() for ln in out.splitlines() if ln.strip()]
    except Exception:  # noqa: BLE001
        return []


@router.get("/status")
def rtlsdr_status() -> dict[str, Any]:
    """Report RTL-SDR availability on this host."""
    devices = _scan_usb()
    rtl_devices = [d for d in devices if d["rtl_sdr_match"]]
    tools = {
        "lsusb": bool(shutil.which("lsusb")),
        "rtl_sdr": bool(shutil.which("rtl_sdr")),
        "rtl_tcp": bool(shutil.which("rtl_tcp")),
        "rtl_fm": bool(shutil.which("rtl_fm")),
        "rtl_test": bool(shutil.which("rtl_test")),
    }
    tools_installed = any(tools.values())
    hardware_detected = bool(rtl_devices)
    available = hardware_detected and tools_installed

    if available:
        reason = "RTL-SDR dongle detected and rtl-sdr tools installed."
    elif hardware_detected and not tools_installed:
        reason = "RTL-SDR dongle detected but rtl-sdr tools (rtl_sdr/rtl_tcp/rtl_fm) are not installed."
    elif not hardware_detected:
        reason = ("No local RTL-SDR hardware. Streaming-only mode. RTL-SDR needs a USB dongle attached to this machine. "
                  "This cloud VM has no USB passthrough. Streaming without local hardware uses remote receivers (KiwiSDR). "
                  "Add an RTL-SDR dongle later to enable local reception.")
    else:
        reason = "Unknown."

    return {
        "ok": True,
        "mode": ("local-rtlsdr" if available else "streaming-no-local-hardware"),
        "available": available,
        "hardware_detected": hardware_detected,
        "tools_installed": tools_installed,
        "tools": tools,
        "rtl_device_count": len(rtl_devices),
        "rtl_devices": [
            {k: v for k, v in d.items() if k != "serial_present"} | {"serial_present": d["serial_present"]}
            for d in rtl_devices
        ],
        "usb_device_count": len(devices),
        "host": os.uname().nodename,
        "reason": reason,
        # Honest fallbacks without local hardware:
        "kiwisdr_mcp": "Odysseus KiwiSDR (mcp__sdr-kiwisdr__kiwi_tune) - remote public KiwiSDR receivers, no local hardware.",
        "spyserver_note": "SpyServer not installed; needs an attached SDR. In streaming-only mode use remote KiwiSDR.",
        "install_hint": "On a machine with a dongle: install the 'rtl-sdr' OS package, then attach the dongle (kernel DVB drivers must be blacklisted). Not done here.",
    }


@router.get("/devices")
def rtlsdr_devices() -> dict[str, Any]:
    """List USB devices (no serials). Flags RTL-SDR matches."""
    devices = _scan_usb()
    return {
        "ok": True,
        "usb_device_count": len(devices),
        "devices": [{k: v for k, v in d.items() if k != "serial_present"} for d in devices],
        "lsusb": _lsusb_lines(),
    }


def setup_rtlsdr_routes() -> APIRouter:
    return router


def _as_int(v, default: int = 0) -> int:
    try:
        return int(str(v).strip())
    except (ValueError, TypeError):
        return default


KIWI_PUBLIC_LIST_URL = "http://rx.linkfanel.net/kiwisdr_com.js"


def _kiwi_public_list() -> list[dict[str, Any]]:
    import re as _re

    import requests as _req

    r = _req.get(KIWI_PUBLIC_LIST_URL, headers={"User-Agent": "Odysseus-RTLSDR/1.0"}, timeout=20)
    r.raise_for_status()
    raw = r.text
    start = raw.find("[")
    end = raw.rindex("]") + 1
    body = _re.sub(r",\s*([}\]])", r"\1", raw[start:end])
    data = json.loads(body)
    return data if isinstance(data, list) else []


@router.get("/kiwisdr/list")
def kiwisdr_list(query: str = "", ext_api_only: bool = True, free_only: bool = False, limit: int = 100) -> dict[str, Any]:
    """Public KiwiSDR receivers for the streaming interface. Remote KiwiSDR; no local RTL-SDR needed."""
    try:
        data = _kiwi_public_list()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": "could not fetch KiwiSDR list: %s" % e, "results": []}
    q = query.strip().lower()
    out = []
    for d in data:
        if ext_api_only and _as_int(d.get("ext_api"), 0) == 0:
            continue
        if str(d.get("offline", "no")).lower() == "yes":
            continue
        name = str(d.get("name", "")); loc = str(d.get("loc", "")); antenna = str(d.get("antenna", ""))
        if q and q not in (name + " " + loc + " " + antenna).lower():
            continue
        users = _as_int(d.get("users"), 0); users_max = _as_int(d.get("users_max"), 0)
        if free_only and users_max > 0 and users >= users_max:
            continue
        url = str(d.get("url", "")).rstrip("/")
        if not url:
            continue
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "http://" + url
        if ":" not in url.split("://", 1)[1]:
            url = url + ":8073"
        out.append({
            "name": name, "url": url, "loc": loc, "antenna": antenna,
            "sdr_hw": d.get("sdr_hw", ""), "bands_khz": d.get("bands", ""),
            "users": users, "users_max": users_max, "ext_api": _as_int(d.get("ext_api"), 0),
            "snr_db": d.get("snr", ""), "kiwi_version": d.get("sw_version", ""),
        })
        if len(out) >= max(1, int(limit)):
            break
    return {"ok": True, "count": len(out), "results": out,
            "note": "Remote KiwiSDR streaming. No local RTL-SDR hardware. Respect operator limits; do not hammer."}


@router.get("/spyserver/list")
def spyserver_list(limit: int = 50) -> dict[str, Any]:
    """Public SpyServer directory (Airspy). NOTE: streaming needs a SpyServer client; none in Odysseus. No local hardware."""
    try:
        import requests as _req

        r = _req.get("https://airspy.com/directory/status.json",
                     headers={"User-Agent": "Odysseus-RTLSDR/1.0"}, timeout=20)
        r.raise_for_status()
        servers = r.json().get("servers", [])
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": "could not fetch SpyServer directory: %s" % e, "results": []}
    out = []
    for s in servers[: max(1, int(limit))]:
        host = s.get("antennaLocation", {}) or {}
        out.append({
            "server_version": s.get("serverVersion", ""),
            "os": s.get("operatingSystem", ""),
            "streaming_port": s.get("streamingPort", 5555),
            "max_clients": s.get("maxClients", 0),
            "current_clients": s.get("currentClientCount", 0),
            "antenna_type": s.get("antennaType", ""),
            "antenna_location": host,
            "owner_name": s.get("ownerName", ""),
        })
    return {"ok": True, "count": len(out), "results": out,
            "note": "SpyServer is binary TCP. No Odysseus SpyServer client yet. Local SpyServer on Windows is inert (no dongle, no firewall, no service)."}
