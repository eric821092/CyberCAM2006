"""NetworkManager-backed K230 Wi-Fi AP for the local DMS RTSP viewer."""

from __future__ import annotations

import os
import ipaddress
import re
import subprocess


class HotspotError(RuntimeError):
    """Raised when the local RTSP hotspot cannot be started safely."""


class K230Hotspot:
    """Starts a WPA2 AP using the CyberCAM Linux NetworkManager runtime."""

    CONNECTION_NAME = "CyberCAM-DMS"
    INTERFACE = "wlan0"

    def __init__(self, ssid: str | None = None, password: str | None = None) -> None:
        self.ssid = ssid or os.environ.get("DMS_AP_SSID", self.CONNECTION_NAME)
        self._password = password if password is not None else os.environ.get("DMS_AP_PASSWORD")
        self.ip: str | None = None

    def start(self) -> str:
        """Create the K230 AP and return its IPv4 address.

        CyberCAM runs CPython, where importing CanMV's MicroPython
        ``libs.Network`` is unsafe. NetworkManager is the supported Linux AP
        path and brings up DHCP without an external router.
        """
        # WPA2/WPA3 personal mode requires eight or more characters.  The
        # credential remains deployment-only and must not be committed here.
        if not self._password or len(self._password) < 8:
            raise HotspotError("DMS_AP_PASSWORD must contain at least 8 characters")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,30}", self.ssid):
            raise HotspotError("DMS_AP_SSID contains unsupported characters")
        try:
            result = subprocess.run(
                ["nmcli", "--wait", "15", "device", "wifi", "hotspot",
                 "ifname", self.INTERFACE, "con-name", self.CONNECTION_NAME,
                 "ssid", self.ssid, "password", self._password],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, text=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise HotspotError("NetworkManager AP command failed") from error
        if result.returncode != 0:
            raise HotspotError("NetworkManager could not start the local AP")
        self.ip = self._ap_address()
        if self.ip is None:
            raise HotspotError("K230 Wi-Fi AP did not receive a usable address")
        return self.ip

    def _ap_address(self) -> str | None:
        try:
            result = subprocess.run(
                ["nmcli", "-g", "IP4.ADDRESS", "connection", "show",
                 self.CONNECTION_NAME],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        for address in result.stdout.splitlines():
            try:
                return str(ipaddress.ip_interface(address.strip()).ip)
            except ValueError:
                continue
        return None

    def stop(self) -> None:
        """Stop the AP while preserving NetworkManager's protected profile."""
        try:
            subprocess.run(
                ["nmcli", "connection", "down", "id", self.CONNECTION_NAME],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.ip = None
