"""Manage Home Assistant trusted_networks (Trusted Devices) safely in configuration.yaml.

Reads the existing auth_providers block under homeassistant:, reads active non-system user
names from .storage/auth (never passwords or tokens), discovers LAN devices via `ip neigh`
and reverse DNS, and updates only the trusted_networks section while keeping the rest of
configuration.yaml (comments, !include, !secret, other sections) untouched.
"""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess

DEFAULT_CONFIG_DIR = "/mnt/ha-config"
USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_ENTRIES = 64


def config_dir():
    return os.environ.get("KIOSK_HA_CONFIG_DIR") or DEFAULT_CONFIG_DIR


def config_path(base=None):
    return os.path.join(base or config_dir(), "configuration.yaml")


def auth_path(base=None):
    return os.path.join(base or config_dir(), ".storage", "auth")


def load_users(base=None):
    """Return active non-system HA users as [{id, name}], never secrets."""
    path = auth_path(base)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    users = []
    for row in (data.get("data") or {}).get("users") or []:
        if not isinstance(row, dict) or row.get("system_generated") or not row.get("is_active", True):
            continue
        uid, name = str(row.get("id") or "").strip(), str(row.get("name") or "").strip()
        if uid and name and USER_ID_RE.fullmatch(uid):
            users.append({"id": uid, "name": name})
    users.sort(key=lambda u: u["name"].lower())
    return users


def _indent_of(line):
    return len(line) - len(line.lstrip(" "))


def _find_top_section(lines, key):
    """Return (start_idx, end_idx) for a top-level YAML mapping key like 'homeassistant:'."""
    prefix = f"{key}:"
    for idx, line in enumerate(lines):
        if not line.startswith(" ") and line.strip().startswith(prefix) and not line.strip().startswith("#"):
            end = idx + 1
            while end < len(lines):
                s = lines[end].strip()
                if s and not s.startswith("#") and _indent_of(lines[end]) == 0:
                    break
                end += 1
            return idx, end
    return None, None


def _find_sub_section(lines, start, end, key):
    """Find a child key (e.g. 'auth_providers:') inside [start+1, end). Returns (idx, sub_end, indent)."""
    prefix = f"{key}:"
    for idx in range(start + 1, end):
        stripped = lines[idx].strip()
        if not stripped or stripped.startswith("#"):
            continue
        ind = _indent_of(lines[idx])
        if stripped.startswith(prefix):
            sub_end = idx + 1
            while sub_end < end:
                s = lines[sub_end].strip()
                if not s or s.startswith("#"):
                    sub_end += 1
                    continue
                cur_ind = _indent_of(lines[sub_end])
                if cur_ind < ind or (cur_ind == ind and not s.startswith("-")):
                    break
                sub_end += 1
            # Trim trailing blank/comment lines that belong to what follows
            while sub_end > idx + 1 and (not lines[sub_end - 1].strip() or lines[sub_end - 1].strip().startswith("#")):
                sub_end -= 1
            return idx, sub_end, ind
    return None, None, None


def _parse_provider_items(lines, start, end):
    """Split auth_providers list items into [(item_lines, type_name)]."""
    items = []
    cur = []
    list_ind = None
    for idx in range(start + 1, end):
        line = lines[idx]
        s = line.strip()
        if not s or s.startswith("#"):
            if cur:
                cur.append(line)
            continue
        ind = _indent_of(line)
        if s.startswith("- ") and (list_ind is None or ind == list_ind):
            if cur:
                items.append(cur)
            list_ind = ind
            cur = [line]
        else:
            cur.append(line)
    if cur:
        items.append(cur)
    parsed = []
    for item in items:
        ptype = ""
        for line in item:
            m = re.match(r"^\s*-?\s*type:\s*([A-Za-z0-9_-]+)", line)
            if m:
                ptype = m.group(1)
                break
        parsed.append((item, ptype))
    return parsed, list_ind


def _parse_trusted_block(item_lines):
    networks, users, allow_bypass = [], {}, True
    section = None
    section_ind = 0
    for raw in item_lines:
        line = raw.split("#", 1)[0].rstrip()
        s = line.strip()
        if not s:
            continue
        ind = _indent_of(line)
        if re.match(r"^-?\s*type:\s*", s):
            section = None
            continue
        if s.startswith("trusted_networks:"):
            section, section_ind = "networks", ind
            continue
        if s.startswith("trusted_users:"):
            section, section_ind = "users", ind
            continue
        m_bypass = re.match(r"^allow_bypass_login:\s*(true|false)\s*$", s, re.I)
        if m_bypass:
            allow_bypass = m_bypass.group(1).lower() == "true"
            section = None
            continue
        if section == "networks":
            if s.startswith("- "):
                val = s[2:].strip().strip("'\"")
                if val:
                    networks.append(val)
            elif ind <= section_ind:
                section = None
        elif section == "users":
            if ind > section_ind and ":" in s:
                k, v = s.split(":", 1)
                k = k.strip().strip("'\"")
                v = v.strip().strip("'\"")
                if k and v:
                    users[k] = v
            elif ind <= section_ind:
                section = None
    return networks, users, allow_bypass


def read_trusted(base=None):
    path = config_path(base)
    if not os.path.isfile(path):
        return {"ok": True, "available": False, "path": path, "entries": [], "allow_bypass_login": True, "users": []}
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        return {"ok": False, "available": False, "path": path, "error": f"Kunne ikke læse configuration.yaml: {exc}"}

    ha_start, ha_end = _find_top_section(lines, "homeassistant")
    networks, users_map, allow_bypass = [], {}, True
    if ha_start is not None:
        ap_start, ap_end, _ = _find_sub_section(lines, ha_start, ha_end, "auth_providers")
        if ap_start is not None:
            items, _ = _parse_provider_items(lines, ap_start, ap_end)
            for item_lines, ptype in items:
                if ptype == "trusted_networks":
                    networks, users_map, allow_bypass = _parse_trusted_block(item_lines)
                    break

    entries = [{"address": addr, "user_id": users_map.get(addr, "")} for addr in networks]
    return {
        "ok": True,
        "available": True,
        "path": path,
        "entries": entries,
        "allow_bypass_login": allow_bypass,
        "users": load_users(base),
    }


def validate_entries(raw_entries):
    if not isinstance(raw_entries, list) or len(raw_entries) > MAX_ENTRIES:
        raise ValueError("Listen over betroede enheder er ugyldig.")
    seen = set()
    cleaned = []
    for row in raw_entries:
        if not isinstance(row, dict):
            raise ValueError("En række i listen er ugyldig.")
        addr = str(row.get("address") or "").strip()
        uid = str(row.get("user_id") or "").strip()
        if not addr:
            continue
        try:
            net = ipaddress.ip_network(addr, strict=False)
        except ValueError:
            raise ValueError(f"Ugyldig IP-adresse eller netværk: {addr}") from None
        if net.prefixlen == 0:
            raise ValueError("Hele internettet (0.0.0.0/0) må ikke sættes som betroet.")
        norm = str(net.network_address) if net.prefixlen == net.max_prefixlen else str(net)
        if uid and not USER_ID_RE.fullmatch(uid):
            raise ValueError(f"Ugyldigt bruger-ID for {norm}.")
        if norm in seen:
            continue
        seen.add(norm)
        cleaned.append({"address": norm, "user_id": uid})
    return cleaned


def _render_trusted_item(entries, allow_bypass, ind):
    pad = " " * ind
    sub = " " * (ind + 2)
    sub2 = " " * (ind + 4)
    out = [f"{pad}- type: trusted_networks", f"{sub}trusted_networks:"]
    for row in entries:
        out.append(f"{sub}- {row['address']}")
    mapped = [row for row in entries if row.get("user_id")]
    if mapped:
        out.append(f"{sub}trusted_users:")
        for row in mapped:
            out.append(f"{sub2}{row['address']}: {row['user_id']}")
    out.append(f"{sub}allow_bypass_login: {'true' if allow_bypass else 'false'}")
    return out


def save_trusted(raw_entries, allow_bypass=True, base=None):
    path = config_path(base)
    if not os.path.isfile(path):
        return {"ok": False, "error": "Home Assistant configuration.yaml blev ikke fundet."}
    try:
        entries = validate_entries(raw_entries)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    allow_bypass = bool(allow_bypass)

    try:
        with open(path, encoding="utf-8") as fh:
            original = fh.read()
    except OSError as exc:
        return {"ok": False, "error": f"Kunne ikke læse configuration.yaml: {exc}"}

    lines = original.splitlines()
    ha_start, ha_end = _find_top_section(lines, "homeassistant")
    if ha_start is None:
        # Prepend homeassistant: block if missing
        block = ["homeassistant:"]
        if entries:
            block.append("  auth_providers:")
            block.extend(_render_trusted_item(entries, allow_bypass, 2))
            block.append("  - type: homeassistant")
        block.append("")
        new_lines = block + lines
    else:
        ap_start, ap_end, ap_ind = _find_sub_section(lines, ha_start, ha_end, "auth_providers")
        if ap_start is None:
            if entries:
                insert = ["", "  auth_providers:"] + _render_trusted_item(entries, allow_bypass, 2) + ["  - type: homeassistant"]
                # Insert before trailing blank lines of homeassistant section
                pos = ha_end
                while pos > ha_start + 1 and not lines[pos - 1].strip():
                    pos -= 1
                new_lines = lines[:pos] + insert + lines[pos:]
            else:
                new_lines = lines
        else:
            items, list_ind = _parse_provider_items(lines, ap_start, ap_end)
            item_ind = list_ind if list_ind is not None else ap_ind
            others = [item_lines for item_lines, ptype in items if ptype != "trusted_networks"]
            has_ha = any(ptype == "homeassistant" for _, ptype in items)
            if not has_ha:
                others.append([f"{' ' * item_ind}- type: homeassistant"])
            rebuilt = [lines[ap_start]]
            if entries:
                rebuilt.extend(_render_trusted_item(entries, allow_bypass, item_ind))
            for item_lines in others:
                rebuilt.extend(item_lines)
            new_lines = lines[:ap_start] + rebuilt + lines[ap_end:]

    new_text = "\n".join(new_lines) + ("\n" if original.endswith("\n") or not original else "")
    backup_path = path + ".bak-kiosk-warden"
    try:
        shutil.copy2(path, backup_path)
    except OSError:
        pass
    try:
        tmp = path + ".tmp-kiosk-warden"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(new_text)
        os.replace(tmp, path)
    except OSError:
        # CIFS fallback when rename over open file fails
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new_text)
        except OSError as exc:
            return {"ok": False, "error": f"Kunne ikke gemme configuration.yaml: {exc}"}

    return {"ok": True, "entries": entries, "allow_bypass_login": allow_bypass, "restart_required": True}


def _resolve_name(ip):
    try:
        host = socket.gethostbyaddr(ip)[0]
        return host.rstrip(".")
    except OSError:
        return ""


def discover_devices():
    """List LAN IPv4 devices from `ip -4 neigh show` with reverse DNS names."""
    try:
        done = subprocess.run(["ip", "-4", "neigh", "show"], capture_output=True, text=True, timeout=5, check=False)
        raw = done.stdout if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        raw = ""

    found = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        ip_str = parts[0]
        state = parts[-1]
        if state in ("FAILED", "INCOMPLETE"):
            continue
        try:
            ip_obj = ipaddress.IPv4Address(ip_str)
        except ValueError:
            continue
        if not ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
            continue
        if ip_str.startswith("172."):
            continue
        mac = ""
        if "lladdr" in parts:
            idx = parts.index("lladdr")
            if idx + 1 < len(parts):
                mac = parts[idx + 1].lower()
        found[ip_str] = {"ip": ip_str, "mac": mac, "state": state, "name": ""}

    # Resolve reverse DNS in parallel so lookup finishes quickly
    ips = list(found.keys())
    if ips:
        with ThreadPoolExecutor(max_workers=12) as pool:
            for ip_str, name in zip(ips, pool.map(_resolve_name, ips)):
                found[ip_str]["name"] = name

    rows = list(found.values())
    rows.sort(key=lambda r: (0 if r["name"] else 1, 0 if r["state"] == "REACHABLE" else 1, r["name"].lower(), ipaddress.IPv4Address(r["ip"])))
    return rows
