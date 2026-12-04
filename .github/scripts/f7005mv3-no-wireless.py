#!/usr/bin/env python3
"""Apply F7005MV3-only exclusions in the Actions build checkout."""

from pathlib import Path
import json
import re

patches = Path("target/linux/zte/patches-7.3")
for name in (
    "242-pci-zx279133-pcie.patch",
    "321-net-wifi-npu-direct-fastpath.patch",
    "428-net-zx279133-wifi-woe-offload.patch",
):
    (patches / name).unlink(missing_ok=True)

fragment = Path("target/linux/zte/zx279133/config-7.3")
disabled = (
    "PCIE_ZX279133",
    "WIRELESS",
    "WIRELESS_EXT",
    "WLAN",
    "WEXT_CORE",
    "CFG80211",
    "MAC80211",
    "RFKILL",
)
values = "|".join(disabled)
data = re.sub(
    rf"(?m)^(?:CONFIG_(?:{values})=.*|# CONFIG_(?:{values}) is not set)\n",
    "",
    fragment.read_text(),
)
fragment.write_text(data + "".join(f"# CONFIG_{symbol} is not set\n" for symbol in disabled))

dts = Path("target/linux/zte/files/arch/arm64/boot/dts/zte/zx279133-zte-f7005mv3.dts")
dts.write_text(dts.read_text() + "\n/delete-node/ &pcie0;\n/delete-node/ &pcie1;\n/delete-node/ &woe;\n")

modules = Path("feeds/luci/modules")
remove = {
    "base": (
        "htdocs/luci-static/resources/icons/wifi.svg",
        "htdocs/luci-static/resources/icons/wifi_disabled.svg",
    ),
    "network": (
        "htdocs/luci-static/resources/view/network/wireless.js",
        "root/usr/share/ucitrack/luci-mod-network-wireless.json",
    ),
    "status": (
        "htdocs/luci-static/resources/svg/channel_analysis.svg",
        "htdocs/luci-static/resources/svg/wifirate.svg",
        "htdocs/luci-static/resources/svg/wireless.svg",
        "htdocs/luci-static/resources/view/status/channel_analysis.js",
        "htdocs/luci-static/resources/view/status/wireless.js",
        "htdocs/luci-static/resources/view/status/include/60_wifi.js",
    ),
    "dashboard": (
        "htdocs/luci-static/resources/view/dashboard/icons/wireless.svg",
        "htdocs/luci-static/resources/view/dashboard/include/30_wifi.js",
    ),
}

for module, paths in remove.items():
    directory = modules / ("luci-base" if module == "base" else f"luci-mod-{module}")
    makefile = directory / "Makefile"
    if makefile.exists():
        updated = []
        for line in makefile.read_text().splitlines(keepends=True):
            if line.startswith("LUCI_DEPENDS:="):
                line = re.sub(r" \+(?:rpcd-mod-iwinfo|libiwinfo)(?=\s|$)", "", line)
            updated.append(line)
        makefile.write_text("".join(updated))
    for path in paths:
        (directory / path).unlink(missing_ok=True)

def remove_wireless_acl(value):
    if isinstance(value, dict):
        return {
            key: remove_wireless_acl(child)
            for key, child in value.items()
            if key not in ("iwinfo", "hostapd.*", "/sbin/wifi")
        }
    if isinstance(value, list):
        return [remove_wireless_acl(child) for child in value if child != "wireless"]
    return value

for module in ("network", "status"):
    share = modules / f"luci-mod-{module}" / "root/usr/share"
    for file in sorted((share / "luci/menu.d").glob("*.json")):
        data = json.loads(file.read_text())
        filtered = {
            key: node for key, node in data.items()
            if not (
                key.endswith("/wireless")
                or "wireless" in node.get("depends", {}).get("uci", {})
            )
        }
        if data != filtered:
            file.write_text(json.dumps(filtered, ensure_ascii=False, indent="\t") + "\n")
    for file in sorted((share / "rpcd/acl.d").glob("*.json")):
        data = json.loads(file.read_text())
        filtered = remove_wireless_acl({
            key: node for key, node in data.items()
            if key not in ("luci-mod-status-index-wifi", "luci-mod-status-channel_analysis")
        })
        if data != filtered:
            file.write_text(json.dumps(filtered, ensure_ascii=False, indent="\t") + "\n")
