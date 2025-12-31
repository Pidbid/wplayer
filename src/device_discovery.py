# 负责局域网内设备发现与缓存。

from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

import aiohttp
import xml.etree.ElementTree as ET


SSDP_ADDR = ("239.255.255.250", 1900)
SSDP_ST = "urn:schemas-upnp-org:device:MediaRenderer:1"
SSDP_MX = 2
SSDP_TIMEOUT = 3


@dataclass
class DeviceInfo:
    id: str
    name: str
    addr: str
    location: str
    control_url: str
    service_type: str


class DeviceRegistry:
    def __init__(self) -> None:
        self._devices: Dict[str, DeviceInfo] = {}

    def update(self, device: DeviceInfo) -> None:
        self._devices[device.id] = device

    def all(self) -> List[DeviceInfo]:
        return list(self._devices.values())


class DeviceDiscovery:
    def __init__(self, registry: DeviceRegistry) -> None:
        self._registry = registry

    async def discover(self, timeout: int = SSDP_TIMEOUT) -> List[DeviceInfo]:
        responses = await _ssdp_discover(timeout=timeout)
        devices: List[DeviceInfo] = []
        async with aiohttp.ClientSession() as session:
            for resp in responses:
                location = resp.get("location")
                if not location:
                    continue
                device = await _fetch_device_info(session, location)
                if device:
                    self._registry.update(device)
                    devices.append(device)
        return devices


async def _ssdp_discover(timeout: int) -> List[Dict[str, str]]:
    message = "\r\n".join(
        [
            "M-SEARCH * HTTP/1.1",
            f"HOST: {SSDP_ADDR[0]}:{SSDP_ADDR[1]}",
            'MAN: "ssdp:discover"',
            f"MX: {SSDP_MX}",
            f"ST: {SSDP_ST}",
            "\r\n",
        ]
    )

    loop = asyncio.get_event_loop()
    responses: List[Dict[str, str]] = []

    def _parse(data: bytes) -> Optional[Dict[str, str]]:
        try:
            text = data.decode("utf-8", errors="ignore")
        except UnicodeDecodeError:
            return None
        lines = [line.strip() for line in text.split("\r\n") if line.strip()]
        headers: Dict[str, str] = {}
        for line in lines[1:]:
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            headers[key.lower()] = value.strip()
        return headers

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.settimeout(timeout)

    try:
        sock.sendto(message.encode("utf-8"), SSDP_ADDR)
        end = loop.time() + timeout
        while loop.time() < end:
            try:
                data, addr = await loop.run_in_executor(None, sock.recvfrom, 65507)
            except socket.timeout:
                break
            headers = _parse(data)
            if headers:
                headers["_from"] = addr[0]
                responses.append(headers)
    finally:
        sock.close()

    return responses


async def _fetch_device_info(session: aiohttp.ClientSession, location: str) -> Optional[DeviceInfo]:
    try:
        async with session.get(location, timeout=5) as resp:
            if resp.status != 200:
                return None
            text = await resp.text()
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None

    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None

    ns = {"d": "urn:schemas-upnp-org:device-1-0"}
    device_node = root.find(".//d:device", ns)
    if device_node is None:
        return None

    udn = _find_text(device_node, "d:UDN", ns) or "unknown"
    name = _find_text(device_node, "d:friendlyName", ns) or "Unknown Renderer"
    services = device_node.findall(".//d:service", ns)

    service_type = ""
    control_url = ""
    for service in services:
        s_type = _find_text(service, "d:serviceType", ns)
        if s_type and "AVTransport" in s_type:
            service_type = s_type
            control_url = _find_text(service, "d:controlURL", ns) or ""
            break

    if not service_type or not control_url:
        return None

    base = _base_url(location, root, ns)
    control_url = urljoin(base, control_url)
    addr = urlparse(location).hostname or ""

    return DeviceInfo(
        id=udn,
        name=name,
        addr=addr,
        location=location,
        control_url=control_url,
        service_type=service_type,
    )


def _find_text(node: ET.Element, path: str, ns: Dict[str, str]) -> Optional[str]:
    found = node.find(path, ns)
    return found.text.strip() if found is not None and found.text else None


def _base_url(location: str, root: ET.Element, ns: Dict[str, str]) -> str:
    base = root.find(".//d:URLBase", ns)
    if base is not None and base.text:
        return base.text.strip()
    parsed = urlparse(location)
    return f"{parsed.scheme}://{parsed.netloc}"
