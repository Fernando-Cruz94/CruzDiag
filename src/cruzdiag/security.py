"""Antivirus, firewall and disk encryption. Advanced level. It only reads.

None of them needs an administrator, and nothing is turned on or off.
"""

import psutil

from cruzdiag import services, windows
from cruzdiag.crash import log
from cruzdiag.model import Check, Context, Skipped, Step

OLD = 7  # Days. An antivirus gets new definitions every day.
DEFENDER = "{D68DDC3A-831F-4FAE-9E44-DA132C1ACF46}"
# What Security Center packs in ``productState``: whether it protects, and its definitions.
STATE, ON = 0xF000, 0x1000  # Off is 0, paused is 0x2000 and expired is 0x3000.
OUTDATED = 0x10
PROFILES = 3  # Domain, private and public.
# Security Center does not exist in Windows Server, and other makers can remove Defender. One
# that is missing must not lose the other.
ANTIVIRUS = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$p = $d = $null
try {
  $p = @(Get-CimInstance -Namespace root/SecurityCenter2 AntiVirusProduct |
    Select-Object @{ n = 'Id'; e = { "$($_.instanceGuid)" } },
      @{ n = 'State'; e = { [int]$_.productState } })
} catch { }
try {
  $s = Get-CimInstance -Namespace root/Microsoft/Windows/Defender MSFT_MpComputerStatus
  if ($s) {
    $d = @{ On = [bool]$s.AntivirusEnabled; Live = [bool]$s.RealTimeProtectionEnabled
      Days = [int]$s.AntivirusSignatureAge }
  }
} catch { }
@{ products = $p; defender = $d }"""
    + windows.TO_JSON
)
# ActiveStore is what really applies, with the rules of a company already in it.
FIREWALL = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$f = $null
$p = @()
try {
  $f = @(Get-NetFirewallProfile -PolicyStore ActiveStore |
    Select-Object @{ n = 'On'; e = { [int]$_.Enabled } })
} catch { }
try {
  $p = @(Get-CimInstance -Namespace root/SecurityCenter2 FirewallProduct |
    Select-Object @{ n = 'State'; e = { [int]$_.productState } })
} catch { }
@{ profiles = $f; products = $p }"""
    + windows.TO_JSON
)
# The class of BitLocker needs an administrator. This is what File Explorer shows to anyone.
BITLOCKER = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$s = New-Object -ComObject Shell.Application
$v = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
  $n = $s.NameSpace("$($_.DeviceID)\")
  $c = if ($n) { $n.Self.ExtendedProperty('System.Volume.BitLockerProtection') }
  @{ Code = $c }
}
@{ drives = @($v) }"""
    + windows.TO_JSON
)
PROTECTED = (1, 3, 6)  # On, encrypting now, and locked.
NOT_PROTECTED = (2, 4, 7, 8)  # Off, decrypting, cannot be encrypted, and waiting for activation.
SUSPENDED = 5


def _number(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Expected a whole number")
    return value


def _active(state: object) -> bool:
    return _number(state) & STATE == ON


def summarize_antivirus(raw: dict) -> dict:
    products, defender = raw["products"], raw["defender"]
    if products is None and defender is None:
        raise ValueError("Windows did not say which antivirus there is")
    if defender is not None:
        if type(defender["On"]) is not bool or type(defender["Live"]) is not bool:
            raise ValueError("Invalid state of Defender")
        _number(defender["Days"])
    rows = [] if products is None else windows.rows(raw, "products")
    active = [row for row in rows if _active(row["State"])]
    # Defender gives its own details, so its row only counts when they are missing.
    if defender is not None:
        active = [row for row in active if row["Id"].upper() != DEFENDER]
    return {
        "active": len(active),
        "outdated": sum(bool(row["State"] & OUTDATED) for row in active),
        "defender": defender,
    }


def check_antivirus(context: Context) -> Check:
    found = windows.read(context, "antivirus", ANTIVIRUS, summarize_antivirus)
    defender = found["defender"]
    if found["active"]:  # Defender steps aside when there is another one.
        if found["outdated"] == found["active"]:
            return Check("antivirus", "antivirus_outdated", "warning")
        return Check("antivirus", "antivirus_active", "ok")
    if defender is None or not defender["On"]:
        return Check("antivirus", "antivirus_none", "warning")
    if not defender["Live"]:
        return Check("antivirus", "antivirus_paused", "warning")
    days = defender["Days"]
    if days >= 0xFFFF:  # What Defender says when it never had any.
        return Check("antivirus", "antivirus_outdated", "warning")
    return Check("antivirus", "defender_days", "warning" if days > OLD else "ok", {"days": days})


def summarize_firewall(raw: dict) -> dict:
    others = sum(_active(row["State"]) for row in windows.rows(raw, "products"))
    if raw["profiles"] is None:  # Windows cannot list them while the firewall is stopped.
        return {"off": None, "others": others}
    profiles = [_number(row["On"]) for row in windows.rows(raw, "profiles")]
    if len(profiles) != PROFILES:
        raise ValueError("Expected three profiles")
    return {"off": profiles.count(0), "others": others}


def _service_stopped() -> bool:
    """Without its service, the firewall protects nothing, whatever its profiles say."""
    try:
        return services.ask("mpssvc")[1] in ("stopped", "paused")
    except psutil.NoSuchProcess:
        return True
    except (psutil.Error, OSError) as error:
        log.warning("firewall service not read: %s", type(error).__name__)
        raise Skipped("windows_no_answer") from error


def check_firewall(context: Context) -> Check:
    found = windows.read(context, "firewall", FIREWALL, summarize_firewall)
    if found["others"]:
        return Check("firewall", "firewall_other", "ok")
    if _service_stopped():
        return Check("firewall", "firewall_stopped", "warning")
    if found["off"] is None:
        raise Skipped("windows_no_answer")
    if found["off"]:
        values = {"off": found["off"], "total": PROFILES}
        return Check("firewall", "firewall_off", "warning", values)
    return Check("firewall", "firewall_on", "ok")


def summarize_bitlocker(raw: dict) -> dict:
    codes = [row["Code"] for row in windows.rows(raw, "drives")]
    codes = [_number(code) for code in codes if code is not None]
    found = {
        "on": sum(code in PROTECTED for code in codes),
        "off": sum(code in NOT_PROTECTED for code in codes),
        "paused": codes.count(SUSPENDED),
    }
    if not any(found.values()):
        raise ValueError("Windows did not say if any drive is protected")
    return found | {"unknown": len(raw["drives"]) - sum(found.values())}


def check_bitlocker(context: Context) -> Check:
    """Many people do not use it, so only a suspended one is a warning."""
    found = windows.read(context, "bitlocker", BITLOCKER, summarize_bitlocker)
    status = "warning" if found["paused"] else "ok"
    return Check("bitlocker", "bitlocker_drives", status, dict(found))


STEPS = (
    Step("antivirus", check_antivirus, seconds=1.5, limit=windows.LIMIT, level="advanced"),
    Step("firewall", check_firewall, seconds=2, limit=windows.LIMIT, level="advanced"),
    Step("bitlocker", check_bitlocker, seconds=1.5, limit=windows.LIMIT, level="advanced"),
)
