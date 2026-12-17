"""Find the native Codex executable. Never invoke npm shell shims."""

from __future__ import annotations

from pathlib import Path

# Write data / append / extended attributes / delete child / attributes,
# delete / change permissions / take ownership, generic all or write.
MUTATING = 0x00000156 | 0x000D0000 | 0x50000000
TRUSTED = {
    "S-1-5-18",  # SYSTEM
    "S-1-5-32-544",  # local Administrators
    "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",  # TrustedInstaller
}


def safe_acl(owner, user, entries):
    trusted = TRUSTED | {user}
    if owner not in trusted or entries is None:
        return False
    for (kind, flags), mask, *rest in entries:
        if flags & 8 or kind == 1:  # inherit-only or access denied
            continue
        if kind != 0 or (mask & MUTATING and rest[-1] not in trusted):
            return False
    return True


def safe_path(path):
    """Reject missing DACLs, unfamiliar access grants and shared write access."""
    import win32api
    import win32security as security

    try:
        token = security.OpenProcessToken(win32api.GetCurrentProcess(), 8)
        try:
            sid, _ = security.GetTokenInformation(token, security.TokenUser)
        finally:
            token.Close()
        info = security.GetFileSecurity(str(path), security.OWNER_SECURITY_INFORMATION | security.DACL_SECURITY_INFORMATION)
        acl = info.GetSecurityDescriptorDacl()
        if acl is None:
            return False
        sid_text = security.ConvertSidToStringSid
        entries = [acl.GetAce(i) for i in range(acl.GetAceCount())]
        return safe_acl(
            sid_text(info.GetSecurityDescriptorOwner()), sid_text(sid),
            [(*entry[:-1], sid_text(entry[-1])) for entry in entries],
        )
    except (OSError, win32api.error, TypeError, ValueError):
        return False


def candidates(home: Path, env: dict[str, str]) -> list[str]:
    local = Path(env.get("LOCALAPPDATA", home / "AppData/Local"))
    roaming = Path(env.get("APPDATA", home / "AppData/Roaming"))
    dirs = [home / ".local/bin", local / "Microsoft/WinGet/Links", local / "Programs/Codex"]
    npm = roaming / "npm/node_modules/@openai/codex"
    vendor = Path("vendor/x86_64-pc-windows-msvc/codex")
    dirs.extend([npm / vendor, npm / "node_modules/@openai/codex-win32-x64" / vendor])
    return [str(d) for d in dirs if d.is_absolute()]
