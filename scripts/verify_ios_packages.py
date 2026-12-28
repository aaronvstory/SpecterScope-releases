#!/usr/bin/env python3
"""Verify SpecterScope release packages (.ipa / RootHide .deb) and public repo hygiene.

Standalone stdlib-only verifier for aaronvstory/SpecterScope-releases:
- Release package mode (--dist): checks exact package identity, semver version,
  architecture, archive layout/order/perms/ownership, Info.plist, opaque
  metadata-free icon PNGs (with CRC validation), arm64 iOS Mach-O headers/load
  commands/public-API linkage, signing state & entitlements (XML+DER) &
  CodeResources, safe archive extraction, RootHide ./Applications/SpecterScope.app
  layout & maintainer scripts (sh -n, dual uicache targets, postrm bundle-ID
  fallback, no rm/legacy touches), cross-artifact IPA/DEB parity, SHA256SUMS.txt
  integrity, and zero PII or raw capture leaks.
- Public repository mode (--check-public-repo): enforces exact-path public
  boundary rules (allowlisting only .github/workflows/verify-release.yml and
  scripts/verify_ios_packages.py), read-only workflow invariants, zero symlinks,
  clean PNG metadata & CRCs, valid SVG XML, strict zero-JS HTML CSP, valid
  sample JSON with zero base64 image payloads, valid relative Markdown links,
  and zero PII.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import socket
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib

BUNDLE_ID = "com.specterscope.harness"
DISPLAY_NAME = "SpecterScope"
APP_NAME = "SpecterScope.app"
EXECUTABLE = "SpecterScope"
LEGACY_APP_NAME = "CaptureIntegrity.app"
ARCH = "iphoneos-arm64e"

MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C
CPU_SUBTYPE_ARM64_ALL = 0
MH_EXECUTE = 2
LC_LOAD_DYLIB = 0xC
LC_LOAD_DYLINKER = 0xE
LC_SEGMENT_64 = 0x19
LC_UUID = 0x1B
LC_LOAD_WEAK_DYLIB = 0x80000018
LC_RPATH = 0x8000001C
LC_CODE_SIGNATURE = 0x1D
LC_VERSION_MIN_MACOSX = 0x24
LC_VERSION_MIN_IPHONEOS = 0x25
LC_ENCRYPTION_INFO_64 = 0x2C
LC_BUILD_VERSION = 0x32
PLATFORM_IOS = 2

CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
CSMAGIC_CODEDIRECTORY = 0xFADE0C02
CSMAGIC_EMBEDDED_ENTITLEMENTS = 0xFADE7171
CSMAGIC_EMBEDDED_DER_ENTITLEMENTS = 0xFADE7172
CSSLOT_CODEDIRECTORY = 0
CSSLOT_ENTITLEMENTS = 5
CSSLOT_DER_ENTITLEMENTS = 7
CS_ADHOC = 0x2

SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

BANNED_PATHS = (
    ".ds_store",
    "__macosx",
    ".swift",
    ".py",
    "sample_capture.json",
    "embedded.mobileprovision",
    "sc_info",
    ".jpg",
    ".jpeg",
    ".dng",
    ".heic",
    ".mov",
    ".mp4",
)
NESTED_BUNDLE_SUFFIXES = (".app", ".framework", ".appex", ".xctest", ".bundle", ".plugin")
BANNED_FRAMEWORKS = (
    "WebKit",
    "PrivateFrameworks",
    "SwiftUICore",
)
FORBIDDEN_PNG_CHUNKS = frozenset({b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"})
EXPECTED_ICON_SIZES = {
    "AppIcon60x60@2x.png": (120, 120),
    "AppIcon60x60@3x.png": (180, 180),
    "AppIcon76x76@2x~ipad.png": (152, 152),
    "AppIcon83.5x83.5@2x~ipad.png": (167, 167),
    "AppIcon1024x1024.png": (1024, 1024),
}
ALLOWED_CONTROL_MEMBERS = {".", "./control", "./postinst", "./prerm", "./postrm"}

# Exact-path allowlist for the public distribution repository.
# Keep .github and .py blocked everywhere else so private source/build workflows cannot land.
ALLOWED_PUBLIC_GITHUB_FILES = frozenset({
    ".github/workflows/verify-release.yml",
})
ALLOWED_PUBLIC_SCRIPT_FILES = frozenset({
    "scripts/verify_ios_packages.py",
})
PUBLIC_SKIP_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", "dist"})
PRIVATE_SOURCE_TOP_DIRS = frozenset({
    "engine", "ios", "handover", "packaging", ".github", "DEBIAN", "src", "tools",
})
PRIVATE_SOURCE_EXTS = frozenset({
    ".py", ".swift", ".c", ".h", ".m", ".mm", ".cpp", ".pbxproj", ".xcscheme", ".sh", ".plist",
})
PRIVATE_FORBIDDEN_FILES = frozenset({
    ".env", ".env.example", "sample_capture.json", "observed_checks.json",
})
PLACEHOLDER_USERS = frozenset({
    "user", "username", "mac-user", "win-user", "your-user", "runner", "example", "dev",
})
AI_B64_KEYS = frozenset({"luma64_b64", "jpeg_b64", "crop_b64"})


def fail(msg: str) -> None:
    raise AssertionError(msg)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_codesig_superblob(blob: bytes, label: str) -> dict:
    if len(blob) < 12:
        fail(f"{label}: truncated LC_CODE_SIGNATURE superblob")
    magic, length, count = struct.unpack_from(">III", blob, 0)
    if magic != CSMAGIC_EMBEDDED_SIGNATURE:
        fail(f"{label}: unexpected code signature superblob magic {hex(magic)}")
    if length > len(blob) or 12 + count * 8 > len(blob):
        fail(f"{label}: corrupt code signature superblob bounds")

    cd_info = None
    entitlements = None
    has_der_entitlements = False
    for i in range(count):
        slot_type, slot_off = struct.unpack_from(">II", blob, 12 + i * 8)
        if slot_off + 8 > len(blob):
            fail(f"{label}: corrupt code signature slot offset {slot_off}")
        bm, bl = struct.unpack_from(">II", blob, slot_off)
        if slot_off + bl > len(blob):
            fail(f"{label}: corrupt code signature slot length {bl}")
        payload = blob[slot_off + 8 : slot_off + bl]

        if slot_type == CSSLOT_CODEDIRECTORY and bm == CSMAGIC_CODEDIRECTORY:
            if bl < 44:
                fail(f"{label}: truncated CodeDirectory")
            cd_ver, cd_flags, _hash_off, ident_off, _n_special, _n_code, _code_limit, hash_size, hash_type = (
                struct.unpack_from(">IIIIIIIBB", blob, slot_off + 8)
            )
            ident = blob[slot_off + ident_off : slot_off + bl].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
            cd_info = {
                "version": cd_ver,
                "flags": cd_flags,
                "ident": ident,
                "hash_size": hash_size,
                "hash_type": hash_type,
            }
        elif slot_type == CSSLOT_ENTITLEMENTS and bm == CSMAGIC_EMBEDDED_ENTITLEMENTS:
            try:
                entitlements = plistlib.loads(payload)
            except Exception as exc:
                fail(f"{label}: invalid embedded XML entitlements plist: {exc}")
        elif slot_type == CSSLOT_DER_ENTITLEMENTS and bm == CSMAGIC_EMBEDDED_DER_ENTITLEMENTS:
            has_der_entitlements = len(payload) > 0

    return {
        "cd": cd_info,
        "entitlements": entitlements,
        "has_der_entitlements": has_der_entitlements,
    }


def parse_macho(data: bytes) -> dict:
    if len(data) < 32:
        fail("Mach-O binary truncated")
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, _ = struct.unpack_from("<IIIIIIII", data, 0)
    if magic != MH_MAGIC_64:
        fail(f"unexpected Mach-O magic: {hex(magic)} (expected 64-bit thin arm64)")
    if cputype != CPU_TYPE_ARM64:
        fail(f"unexpected Mach-O cputype: {hex(cputype)} (expected arm64)")
    if (cpusubtype & 0x00FFFFFF) != CPU_SUBTYPE_ARM64_ALL:
        fail(f"unexpected Mach-O cpusubtype: {hex(cpusubtype)} (expected ARM64_ALL)")
    if filetype != MH_EXECUTE:
        fail(f"unexpected Mach-O filetype: {filetype} (expected MH_EXECUTE)")
    if 32 + sizeofcmds > len(data):
        fail("Mach-O load commands exceed file length")

    offset = 32
    end_cmds = 32 + sizeofcmds
    dylibs: list[tuple[str, bool]] = []
    rpaths: list[str] = []
    segments: dict[str, str] = {}
    uuid_hex: str | None = None
    dylinker = None
    codesig_range: tuple[int, int] | None = None
    has_deprecated_version_min = False
    cryptid = None
    platform = None
    minos = None
    for _ in range(ncmds):
        if offset + 8 > end_cmds:
            fail("corrupt Mach-O load commands")
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmdsize < 8 or offset + cmdsize > end_cmds:
            fail(f"corrupt Mach-O load command size: {cmdsize}")
        if cmd == LC_SEGMENT_64 and cmdsize >= 72:
            segname = data[offset + 8 : offset + 24].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            _vmaddr, _vmsize, _fileoff, _filesize, _maxprot, _initprot, nsects, _sflags = struct.unpack_from(
                "<QQQQIIII", data, offset + 24
            )
            if segname not in ("__PAGEZERO", "__LINKEDIT"):
                sect_off = offset + 72
                for _s in range(nsects):
                    if sect_off + 80 > offset + cmdsize:
                        fail(f"corrupt section_64 header in {segname}")
                    sectname = data[sect_off : sect_off + 16].split(b"\x00", 1)[0].decode("ascii", errors="replace")
                    _saddr, ssize, soff, _align, _reloff, _nreloc, sflags = struct.unpack_from(
                        "<QQIIIII", data, sect_off + 32
                    )
                    # Skip S_ZEROFILL (1), S_GB_ZEROFILL (12), and S_THREAD_LOCAL_ZEROFILL (18)
                    if soff > 0 and ssize > 0 and (sflags & 0xFF) not in (1, 12, 18):
                        if soff + ssize > len(data):
                            fail(f"corrupt section bounds for {segname}.{sectname}")
                        segments[f"{segname}.{sectname}"] = hashlib.sha256(data[soff : soff + ssize]).hexdigest()
                    sect_off += 80
        elif cmd == LC_UUID and cmdsize >= 24:
            uuid_hex = data[offset + 8 : offset + 24].hex()
        elif cmd in (LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB):
            if cmdsize < 12:
                fail("truncated LC_LOAD_DYLIB command")
            name_off = struct.unpack_from("<I", data, offset + 8)[0]
            if name_off >= cmdsize:
                fail("invalid LC_LOAD_DYLIB name offset")
            raw = data[offset + name_off : offset + cmdsize].split(b"\x00", 1)[0]
            dylibs.append((raw.decode("utf-8", errors="replace"), cmd == LC_LOAD_WEAK_DYLIB))
        elif cmd == LC_LOAD_DYLINKER:
            if cmdsize < 12:
                fail("truncated LC_LOAD_DYLINKER command")
            name_off = struct.unpack_from("<I", data, offset + 8)[0]
            if name_off >= cmdsize:
                fail("invalid LC_LOAD_DYLINKER name offset")
            raw = data[offset + name_off : offset + cmdsize].split(b"\x00", 1)[0]
            dylinker = raw.decode("utf-8", errors="replace")
        elif cmd == LC_RPATH:
            if cmdsize < 12:
                fail("truncated LC_RPATH command")
            path_off = struct.unpack_from("<I", data, offset + 8)[0]
            if path_off >= cmdsize:
                fail("invalid LC_RPATH path offset")
            raw = data[offset + path_off : offset + cmdsize].split(b"\x00", 1)[0]
            rpaths.append(raw.decode("utf-8", errors="replace"))
        elif cmd == LC_CODE_SIGNATURE:
            if cmdsize < 16:
                fail("truncated LC_CODE_SIGNATURE command")
            dataoff, datasize = struct.unpack_from("<II", data, offset + 8)
            codesig_range = (dataoff, datasize)
        elif cmd in (LC_VERSION_MIN_MACOSX, LC_VERSION_MIN_IPHONEOS):
            has_deprecated_version_min = True
        elif cmd == LC_ENCRYPTION_INFO_64:
            if cmdsize < 20:
                fail("truncated LC_ENCRYPTION_INFO_64 command")
            _cryptoff, _cryptsize, cryptid = struct.unpack_from("<III", data, offset + 8)
        elif cmd == LC_BUILD_VERSION:
            if cmdsize < 24:
                fail("truncated LC_BUILD_VERSION command")
            platform, minos_raw, _sdk, _ntools = struct.unpack_from("<IIII", data, offset + 8)
            minos = f"{(minos_raw >> 16) & 0xFFFF}.{(minos_raw >> 8) & 0xFF}"
        offset += cmdsize

    return {
        "cputype": cputype,
        "cpusubtype": cpusubtype,
        "flags": flags,
        "platform": platform,
        "minos": minos,
        "dylinker": dylinker,
        "rpaths": rpaths,
        "dylibs": dylibs,
        "segments": segments,
        "uuid": uuid_hex,
        "cryptid": cryptid,
        "has_deprecated_version_min": has_deprecated_version_min,
        "has_codesig": codesig_range is not None,
        "codesig_range": codesig_range,
    }


def check_macho(path: Path, *, expect_signed: bool, label: str) -> dict:
    raw = path.read_bytes()
    info = parse_macho(raw)
    if info["platform"] != PLATFORM_IOS:
        fail(f"{label}: expected PLATFORM_IOS (2), got {info['platform']}")
    if info["minos"] != "16.0":
        fail(f"{label}: expected minos 16.0, got {info['minos']}")
    if info["has_deprecated_version_min"]:
        fail(f"{label}: deprecated LC_VERSION_MIN_IPHONEOS present")
    if info["dylinker"] != "/usr/lib/dyld":
        fail(f"{label}: unexpected LC_LOAD_DYLINKER: {info['dylinker']!r}")
    if info["cryptid"] not in (None, 0):
        fail(f"{label}: executable is FairPlay-encrypted (cryptid={info['cryptid']})")
    for rp in info["rpaths"]:
        if not (rp.startswith("@executable_path/") or rp.startswith("@loader_path/")):
            fail(f"{label}: non-relative LC_RPATH: {rp}")

    if expect_signed and not info["has_codesig"]:
        fail(f"{label}: expected LC_CODE_SIGNATURE on RootHide .deb executable")
    if not expect_signed and info["has_codesig"]:
        fail(f"{label}: unexpected LC_CODE_SIGNATURE on unsigned .ipa executable")

    if expect_signed:
        cs_off, cs_size = info["codesig_range"]
        if cs_off + cs_size > len(raw):
            fail(f"{label}: LC_CODE_SIGNATURE extends past EOF")
        cs = parse_codesig_superblob(raw[cs_off : cs_off + cs_size], label)
        cd = cs["cd"]
        if not cd or not (cd["flags"] & CS_ADHOC):
            fail(f"{label}: executable CodeDirectory missing ad-hoc flag (0x2)")
        if cd["ident"] != BUNDLE_ID:
            fail(f"{label}: CodeDirectory identifier={cd['ident']!r}, expected {BUNDLE_ID!r}")
        if cd["hash_type"] != 2:
            fail(f"{label}: CodeDirectory hash_type={cd['hash_type']}, expected SHA-256 (2)")
        ent = cs["entitlements"]
        if not isinstance(ent, dict):
            fail(f"{label}: missing embedded XML entitlements in LC_CODE_SIGNATURE")
        if ent.get("application-identifier") != BUNDLE_ID:
            fail(f"{label}: entitlement application-identifier={ent.get('application-identifier')!r}, expected {BUNDLE_ID!r}")
        if ent.get("com.apple.private.security.container-required") is not True:
            fail(f"{label}: entitlement com.apple.private.security.container-required must be True")
        if not cs["has_der_entitlements"]:
            fail(f"{label}: missing DER entitlements slot (CSSLOT_DER_ENTITLEMENTS) for iOS 15+ AMFI")

    for dylib, is_weak in info["dylibs"]:
        if not (dylib.startswith("/System/Library/Frameworks/") or dylib.startswith("/usr/lib/")):
            fail(f"{label}: unexpected non-system dylib dependency: {dylib}")
        for banned in BANNED_FRAMEWORKS:
            if banned in dylib and not is_weak:
                fail(f"{label}: forbidden strong framework dependency: {dylib}")
    return info


def check_info_plist(raw: bytes, version: str, label: str) -> dict:
    try:
        pl = plistlib.loads(raw)
    except Exception as exc:
        fail(f"{label}: invalid Info.plist: {exc}")

    def scan_macros(obj, where="$"):
        if isinstance(obj, str) and "$(" in obj:
            fail(f"{label}: unresolved Xcode macro at {where}: {obj}")
        elif isinstance(obj, dict):
            for k, v in obj.items():
                scan_macros(v, f"{where}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                scan_macros(v, f"{where}[{i}]")

    scan_macros(pl)

    expected = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleDisplayName": DISPLAY_NAME,
        "CFBundleName": DISPLAY_NAME,
        "CFBundleExecutable": EXECUTABLE,
        "CFBundleShortVersionString": version,
        "CFBundlePackageType": "APPL",
        "CFBundleSupportedPlatforms": ["iPhoneOS"],
        "DTPlatformName": "iphoneos",
        "LSRequiresIPhoneOS": True,
        "MinimumOSVersion": "16.0",
        "UIDeviceFamily": [1],
        "UIRequiresFullScreen": True,
        "UIFileSharingEnabled": True,
        "LSSupportsOpeningDocumentsInPlace": True,
    }
    for k, want in expected.items():
        if pl.get(k) != want:
            fail(f"{label}: Info.plist {k}={pl.get(k)!r}, expected {want!r}")

    build_ver = str(pl.get("CFBundleVersion", ""))
    if not re.fullmatch(r"[1-9][0-9]*", build_ver):
        fail(f"{label}: Info.plist CFBundleVersion must be positive integer string, got {build_ver!r}")

    for perm in ("NSCameraUsageDescription", "NSMotionUsageDescription", "NSMicrophoneUsageDescription"):
        if not pl.get(perm):
            fail(f"{label}: Info.plist missing {perm}")

    icons = pl.get("CFBundleIcons", {}).get("CFBundlePrimaryIcon", {})
    if not icons.get("CFBundleIconFiles") and not icons.get("CFBundleIconName"):
        fail(f"{label}: Info.plist missing CFBundleIcons primary icon metadata")
    return pl


def check_png(
    data: bytes,
    expected: tuple[int, int] | None,
    label: str,
    *,
    require_opaque_rgb: bool = True,
) -> tuple[int, int]:
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        fail(f"{label}: invalid PNG signature")
    pos = 8
    dims = None
    saw_idat = False
    saw_iend = False
    while pos < len(data):
        if pos + 12 > len(data):
            fail(f"{label}: truncated PNG chunk header")
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        if pos + 12 + length > len(data):
            fail(f"{label}: truncated PNG chunk {ctype!r}")
        cdata = data[pos + 8 : pos + 8 + length]
        crc = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])[0]
        calc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if crc != calc:
            fail(f"{label}: PNG CRC mismatch in {ctype!r}")
        if ctype in FORBIDDEN_PNG_CHUNKS:
            fail(f"{label}: forbidden PNG metadata chunk {ctype.decode('ascii')}")
        if ctype == b"IHDR":
            if length != 13:
                fail(f"{label}: invalid IHDR length {length}")
            w, h, bit_depth, color_type = struct.unpack(">IIBB", cdata[:10])
            dims = (w, h)
            if require_opaque_rgb and (bit_depth != 8 or color_type != 2):
                fail(
                    f"{label}: iOS icon PNG must be 8-bit opaque RGB (no alpha), "
                    f"got depth={bit_depth} color_type={color_type}"
                )
        elif ctype == b"IDAT":
            saw_idat = True
        elif ctype == b"IEND":
            saw_iend = True
        pos += 12 + length
    if dims is None or not saw_idat or not saw_iend or pos != len(data):
        fail(f"{label}: incomplete PNG structure")
    if expected and dims != expected:
        fail(f"{label}: expected PNG size {expected}, got {dims}")
    return dims


def collect_pii_terms() -> list[str]:
    ignored = {
        "dev", "root", "localhost", "user", "pcuser", "mac", "host", "runner",
        "admin", "runneradmin", "ubuntu", "github", "actions",
    }
    raw = set()
    for fn in (getpass.getuser,):
        try:
            val = (fn() or "").strip()
            if val:
                raw.add(val)
        except Exception:
            pass
    for key in ("USER", "USERNAME"):
        val = (os.environ.get(key) or "").strip()
        if val:
            raw.add(val)
    try:
        host = (socket.gethostname() or "").strip()
        if host:
            raw.add(host)
            raw.add(host.split(".", 1)[0])
    except Exception:
        pass
    return sorted((t for t in raw if len(t) >= 3 and t.lower() not in ignored), key=len, reverse=True)


def find_pii_matches(blob: bytes, dynamic_terms: list[str], *, allow_placeholder_users: bool = False) -> list[str]:
    hits: list[str] = []

    for m in re.finditer(rb"/Users/([A-Za-z0-9._-]{2,})", blob):
        who = m.group(1).decode("utf-8", errors="replace").lower()
        if allow_placeholder_users and who in PLACEHOLDER_USERS:
            continue
        hits.append("mac_home_path")
        break

    for m in re.finditer(rb"[A-Za-z]:[/\\]+Users[/\\]+([^/\\\s\"'<>]{2,})", blob):
        who = m.group(1).decode("utf-8", errors="replace").lower()
        if allow_placeholder_users and who in PLACEHOLDER_USERS:
            continue
        hits.append("win_home_path")
        break

    patterns = [
        ("tmp_build_path", rb"/var/folders/[A-Za-z0-9._/-]{4,}"),
        (
            "private_ipv4",
            rb"\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
            rb"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
            rb"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})\b",
        ),
        ("tailscale_dns", rb"[A-Za-z0-9._-]+\.ts\.net\b"),
        ("apple_udid", rb"\b0000[0-9A-Fa-f]{4}-[0-9A-Fa-f]{16}\b"),
        ("gh_token", rb"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b"),
        ("pem_private_key", rb"BEGIN\s+[A-Z0-9 ]*PRIVATE\s+KEY"),
    ]
    for name, pat in patterns:
        if re.search(pat, blob, flags=re.I):
            hits.append(name)

    lower = blob.lower()
    for idx, term in enumerate(dynamic_terms):
        needle = term.lower().encode("utf-8")
        # Require non-alphanumeric boundaries to avoid random binary/symbol collisions.
        if re.search(rb"(?<![a-z0-9])" + re.escape(needle) + rb"(?![a-z0-9])", lower):
            hits.append(f"dynamic_term[{idx}]")
    return hits


def scan_bytes_for_pii(
    blob: bytes,
    label: str,
    dynamic_terms: list[str],
    *,
    allow_placeholder_users: bool = False,
) -> None:
    hits = find_pii_matches(blob, dynamic_terms, allow_placeholder_users=allow_placeholder_users)
    if hits:
        fail(f"{label}: PII/secret pattern matched ({', '.join(hits)})")


def verify_code_resources(app_dir: Path, label: str) -> None:
    cr_path = app_dir / "_CodeSignature" / "CodeResources"
    if not cr_path.is_file() or cr_path.is_symlink():
        fail(f"{label}: missing _CodeSignature/CodeResources")
    cr = plistlib.loads(cr_path.read_bytes())
    for rel, expected_sha1 in cr.get("files", {}).items():
        fp = app_dir / rel
        if not fp.is_file():
            fail(f"{label}: CodeResources references missing file {rel}")
        if hashlib.sha1(fp.read_bytes()).digest() != expected_sha1:
            fail(f"{label}: CodeResources SHA-1 mismatch for {rel}")
    for rel, entry in cr.get("files2", {}).items():
        fp = app_dir / rel
        if not fp.is_file():
            fail(f"{label}: CodeResources files2 references missing file {rel}")
        if hashlib.sha256(fp.read_bytes()).digest() != entry.get("hash2"):
            fail(f"{label}: CodeResources SHA-256 mismatch for {rel}")


def verify_app_bundle(app_dir: Path, version: str, *, expect_signed: bool, label: str, pii_terms: list[str]) -> dict:
    exe = app_dir / EXECUTABLE
    plist_path = app_dir / "Info.plist"
    pkginfo = app_dir / "PkgInfo"
    if not exe.is_file() or exe.is_symlink():
        fail(f"{label}: missing executable {EXECUTABLE}")
    if not plist_path.is_file() or plist_path.is_symlink():
        fail(f"{label}: missing Info.plist")
    if not pkginfo.is_file() or pkginfo.is_symlink() or pkginfo.read_bytes() != b"APPL????":
        fail(f"{label}: missing or invalid PkgInfo")

    check_info_plist(plist_path.read_bytes(), version, label)
    macho_info = check_macho(exe, expect_signed=expect_signed, label=label)
    if expect_signed:
        verify_code_resources(app_dir, label)

    # Verify icons (either Xcode-compiled Assets.car or explicit AppIcon PNG set).
    has_car = (app_dir / "Assets.car").is_file() and (app_dir / "Assets.car").stat().st_size > 0
    if not has_car:
        for fname, dims in EXPECTED_ICON_SIZES.items():
            p = app_dir / fname
            if not p.is_file() or p.is_symlink():
                fail(f"{label}: missing icon file {fname} (and no Assets.car)")
            check_png(p.read_bytes(), dims, f"{label}:{fname}", require_opaque_rgb=True)

    hashes: dict[str, str] = {}
    for entry in sorted(app_dir.rglob("*")):
        if entry.is_symlink():
            fail(f"{label}: symlink forbidden in app bundle: {entry.relative_to(app_dir).as_posix()}")
        rel = entry.relative_to(app_dir).as_posix()
        rel_l = rel.lower()
        if entry.is_dir():
            for suf in NESTED_BUNDLE_SUFFIXES:
                if rel_l.endswith(suf):
                    fail(f"{label}: unexpected nested bundle inside app: {rel}")
            continue
        if not entry.is_file():
            fail(f"{label}: special file forbidden in app bundle: {rel}")
        for bad in BANNED_PATHS:
            if rel_l.endswith(bad) or f"/{bad}" in f"/{rel_l}":
                fail(f"{label}: forbidden file in app bundle: {rel}")
        if not expect_signed and rel_l.startswith("_codesignature/"):
            fail(f"{label}: unexpected _CodeSignature in unsigned IPA")
        raw = entry.read_bytes()
        if entry.suffix.lower() == ".png":
            check_png(raw, None, f"{label}:{rel}", require_opaque_rgb=True)
        elif entry.suffix.lower() != ".car":
            scan_bytes_for_pii(raw, f"{label}:{rel}", pii_terms)
        hashes[rel] = sha256_file(entry)

    return {"macho": macho_info, "hashes": hashes}


def parse_ar_members(data: bytes, label: str) -> list[tuple[str, int, int, int, bytes]]:
    if len(data) < 8 or data[:8] != b"!<arch>\n":
        fail(f"{label}: invalid ar archive header")
    pos = 8
    members = []
    while pos < len(data):
        if pos + 60 > len(data):
            fail(f"{label}: truncated ar member header")
        hdr = data[pos : pos + 60]
        if hdr[58:60] != b"`\n":
            fail(f"{label}: corrupt ar header terminator")
        name = hdr[0:16].decode("ascii").strip().rstrip("/")
        uid = int(hdr[28:34].decode("ascii").strip() or "0")
        gid = int(hdr[34:40].decode("ascii").strip() or "0")
        mode = int(hdr[40:48].decode("ascii").strip() or "0", 8)
        size = int(hdr[48:58].decode("ascii").strip())
        if pos + 60 + size > len(data):
            fail(f"{label}: truncated ar member body for {name}")
        body = data[pos + 60 : pos + 60 + size]
        members.append((name, uid, gid, mode, body))
        pos += 60 + size + (size % 2)
    return members


def safe_extract_ipa(zf: zipfile.ZipFile, dest: Path, prefix: str, pii_terms: list[str]) -> None:
    dest_resolved = dest.resolve()
    bad_zip = zf.testzip()
    if bad_zip is not None:
        fail(f"IPA ZIP CRC failure on member: {bad_zip}")
    infos = zf.infolist()
    if not infos:
        fail("IPA archive is empty")

    exe_entry = f"{prefix}{EXECUTABLE}"
    saw_exe = False
    seen_names: set[str] = set()
    for zi in infos:
        name = zi.filename
        if name in seen_names:
            fail(f"duplicate ZIP entry in IPA: {name}")
        seen_names.add(name)
        if "\\" in name or name.startswith("/") or ".." in PurePosixPath(name).parts:
            fail(f"unsafe path in IPA: {name}")
        if not (name == "Payload/" or name == prefix or name.startswith(prefix)):
            fail(f"unexpected IPA path outside {prefix}: {name}")

        mode = zi.external_attr >> 16
        file_type = stat.S_IFMT(mode)
        if file_type == stat.S_IFLNK:
            fail(f"symlink forbidden in IPA: {name}")
        if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
            fail(f"unsupported special file mode {oct(mode)} in IPA: {name}")

        perm = stat.S_IMODE(mode)
        if name == exe_entry:
            saw_exe = True
            if perm != 0o755:
                fail(f"IPA executable permissions={oct(perm)}, expected 0o755")
        elif not zi.is_dir() and perm and (perm & 0o444) != 0o444:
            fail(f"IPA file {name} is not world-readable: {oct(perm)}")
        scan_bytes_for_pii(name.encode("utf-8"), f"ipa:entry:{name}", pii_terms)

        target = (dest_resolved / name).resolve()
        if not target.is_relative_to(dest_resolved):
            fail(f"extracted IPA path escapes target directory: {name}")
        if zi.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(zi, "r") as src, target.open("wb") as dst:
                dst.write(src.read())

    if not saw_exe:
        fail(f"IPA missing executable {exe_entry}")


def verify_ipa(ipa_path: Path, version: str, pii_terms: list[str]) -> dict:
    if not ipa_path.is_file() or ipa_path.is_symlink():
        fail(f"missing IPA: {ipa_path}")
    with zipfile.ZipFile(ipa_path, "r") as zf:
        prefix = f"Payload/{APP_NAME}/"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            safe_extract_ipa(zf, tmp_path, prefix, pii_terms)
            return verify_app_bundle(
                tmp_path / "Payload" / APP_NAME,
                version,
                expect_signed=False,
                label="IPA",
                pii_terms=pii_terms,
            )


def parse_deb_control(fields: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in fields.splitlines():
        if not line.strip():
            continue
        if line[0] in (" ", "\t"):
            continue
        if ":" not in line:
            fail(f"malformed deb control line: {line!r}")
        k, v = line.split(":", 1)
        key = k.strip()
        if key in meta:
            fail(f"duplicate deb control field: {key}")
        meta[key] = v.strip()
    return meta


def verify_deb(deb_path: Path, version: str, pii_terms: list[str]) -> dict:
    if not deb_path.is_file() or deb_path.is_symlink():
        fail(f"missing .deb: {deb_path}")

    ar_members = parse_ar_members(deb_path.read_bytes(), "DEB")
    if len(ar_members) != 3:
        fail(f"DEB expected 3 ar members (debian-binary, control.tar.*, data.tar.*), got {len(ar_members)}")
    m0, m1, m2 = ar_members
    if m0[0] != "debian-binary" or m0[4] != b"2.0\n":
        fail(f"DEB invalid debian-binary member: name={m0[0]!r}, content={m0[4]!r}")
    if not m1[0].startswith("control.tar."):
        fail(f"DEB member[1] must be control.tar.*, got {m1[0]!r}")
    if not m2[0].startswith("data.tar."):
        fail(f"DEB member[2] must be data.tar.*, got {m2[0]!r}")
    for mname, uid, gid, _mode, _body in ar_members:
        if uid != 0 or gid != 0:
            fail(f"DEB ar member {mname} has non-root uid/gid {uid}/{gid}")

    # Inspect control.tar.* ownership, permissions, and allowed member set.
    with tarfile.open(fileobj=io.BytesIO(m1[4]), mode="r:*") as tf:
        for member in tf.getmembers():
            if ".." in PurePosixPath(member.name).parts:
                fail(f"DEB control tar entry has path traversal: {member.name}")
            norm = member.name.rstrip("/") or "."
            if member.uid != 0 or member.gid != 0 or member.uname != "root" or member.gname != "root":
                fail(
                    f"DEB control tar entry {member.name} has non-root owner "
                    f"{member.uname}/{member.gname} ({member.uid}/{member.gid})"
                )
            if not (member.isfile() or member.isdir()):
                fail(f"DEB control tar contains non-regular entry: {member.name}")
            if norm not in ALLOWED_CONTROL_MEMBERS:
                fail(f"DEB control tar has unexpected entry: {member.name}")
            if norm == "./control" and member.mode != 0o644:
                fail(f"DEB DEBIAN/control mode={oct(member.mode)}, expected 0o644")
            if norm in ("./postinst", "./prerm", "./postrm") and member.mode != 0o755:
                fail(f"DEB {norm} mode={oct(member.mode)}, expected 0o755")
            scan_bytes_for_pii(member.name.encode("utf-8"), f"deb:ctrl:{member.name}", pii_terms)

    # Inspect data.tar.* ownership, permissions, and RootHide path layout.
    saw_app_exe = False
    allowed_roots = {".", "./Applications", f"./Applications/{APP_NAME}"}
    app_prefix = f"./Applications/{APP_NAME}/"
    with tarfile.open(fileobj=io.BytesIO(m2[4]), mode="r:*") as tf:
        for member in tf.getmembers():
            if ".." in PurePosixPath(member.name).parts:
                fail(f"DEB data tar entry has path traversal: {member.name}")
            norm = member.name.rstrip("/") or "."
            if member.uid != 0 or member.gid != 0 or member.uname != "root" or member.gname != "root":
                fail(
                    f"DEB data tar entry {member.name} has non-root owner "
                    f"{member.uname}/{member.gname} ({member.uid}/{member.gid})"
                )
            if not (member.isfile() or member.isdir()):
                fail(f"DEB data tar contains non-regular entry: {member.name}")
            if norm in ("./var", "./var/jb") or norm.startswith("./var/jb/"):
                fail(f"DEB contains forbidden rootless /var/jb prefix in RootHide iphoneos-arm64e package: {member.name}")
            if LEGACY_APP_NAME in norm:
                fail(f"DEB contains forbidden legacy bundle path: {member.name}")
            if norm not in allowed_roots and not norm.startswith(app_prefix):
                fail(f"DEB contains unexpected path outside ./Applications/{APP_NAME}/: {member.name}")
            if norm == f"./Applications/{APP_NAME}/{EXECUTABLE}":
                saw_app_exe = True
                if member.mode != 0o755:
                    fail(f"DEB executable mode={oct(member.mode)}, expected 0o755")
            elif member.isdir() and member.mode != 0o755:
                fail(f"DEB directory {norm} mode={oct(member.mode)}, expected 0o755")
            elif member.isfile() and member.mode != 0o644:
                fail(f"DEB file {norm} mode={oct(member.mode)}, expected 0o644")
            scan_bytes_for_pii(member.name.encode("utf-8"), f"deb:data:{member.name}", pii_terms)
    if not saw_app_exe:
        fail(f"DEB missing ./Applications/{APP_NAME}/{EXECUTABLE}")

    fields = subprocess.check_output(["dpkg-deb", "-f", str(deb_path)], text=True)
    meta = parse_deb_control(fields)

    expected_meta = {
        "Package": BUNDLE_ID,
        "Name": DISPLAY_NAME,
        "Version": version,
        "Architecture": ARCH,
    }
    for k, want in expected_meta.items():
        if meta.get(k) != want:
            fail(f"deb control {k}={meta.get(k)!r}, expected {want!r}")
    if "firmware (>= 16.0)" not in meta.get("Depends", ""):
        fail(f"deb control missing firmware (>= 16.0): {meta.get('Depends')!r}")
    if not re.fullmatch(r"[1-9][0-9]*", meta.get("Installed-Size", "")):
        fail(f"deb control invalid Installed-Size: {meta.get('Installed-Size')!r}")
    if not meta.get("SileoDepiction", "").endswith(".json"):
        fail(f"deb control missing JSON SileoDepiction: {meta.get('SileoDepiction')!r}")
    if meta.get("Depiction", "").endswith(".json"):
        fail("deb control Depiction must not point to a Sileo .json file (use SileoDepiction only)")
    if "__VERSION__" in fields or "__INSTALLED_SIZE__" in fields:
        fail("deb control contains unexpanded template placeholder")
    scan_bytes_for_pii(fields.encode("utf-8"), "deb:control", pii_terms)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        ctrl_dir = tmp_path / "DEBIAN"
        data_dir = tmp_path / "data"
        subprocess.run(["dpkg-deb", "-e", str(deb_path), str(ctrl_dir)], check=True)
        subprocess.run(["dpkg-deb", "-x", str(deb_path), str(data_dir)], check=True)

        if not (ctrl_dir / "control").read_bytes().endswith(b"\n"):
            fail("deb DEBIAN/control missing trailing newline")

        for script_name in ("postinst", "prerm", "postrm"):
            sp = ctrl_dir / script_name
            if not sp.is_file() or sp.is_symlink():
                fail(f"deb missing DEBIAN/{script_name}")
            if not os.access(sp, os.X_OK):
                fail(f"deb DEBIAN/{script_name} is not executable")
            syntax = subprocess.run(["sh", "-n", str(sp)], capture_output=True, text=True)
            if syntax.returncode != 0:
                fail(f"deb DEBIAN/{script_name} failed sh -n syntax check: {syntax.stderr.strip()}")
            text = sp.read_text(encoding="utf-8")
            active_lines = "\n".join(
                line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")
            )
            if "uicache" not in active_lines:
                fail(f"deb DEBIAN/{script_name} missing uicache invocation")
            for required_target in (f"/Applications/{APP_NAME}", f"/var/jb/Applications/{APP_NAME}"):
                if required_target not in active_lines:
                    fail(f"deb DEBIAN/{script_name} missing uicache target {required_target}")
            if LEGACY_APP_NAME in active_lines or "CaptureIntegrity" in active_lines:
                fail(f"deb DEBIAN/{script_name} must not target legacy {LEGACY_APP_NAME}")
            if re.search(r"\brm\b", active_lines):
                fail(f"deb DEBIAN/{script_name} must not invoke rm")
            if script_name == "postrm" and BUNDLE_ID not in active_lines:
                fail(f"deb DEBIAN/postrm missing bundle-id uicache fallback ({BUNDLE_ID})")
            scan_bytes_for_pii(text.encode("utf-8"), f"deb:DEBIAN/{script_name}", pii_terms)

        app_dir = data_dir / "Applications" / APP_NAME
        info = verify_app_bundle(app_dir, version, expect_signed=True, label="DEB", pii_terms=pii_terms)

        if sys.platform == "darwin":
            subprocess.run(["codesign", "--verify", "--strict", "--deep", str(app_dir)], check=True)
            dv = subprocess.check_output(["codesign", "-dv", str(app_dir)], stderr=subprocess.STDOUT, text=True)
            if "flags=0x2(adhoc)" not in dv:
                fail(f"deb app missing flags=0x2(adhoc): {dv}")

        return info


def verify_cross_artifact_parity(ipa_info: dict, deb_info: dict) -> None:
    ipa_hashes = ipa_info["hashes"]
    deb_hashes = deb_info["hashes"]
    expected_non_exe = {k for k in ipa_hashes if k != EXECUTABLE}
    deb_non_exe = {k for k in deb_hashes if k != EXECUTABLE and not k.startswith("_CodeSignature/")}
    if expected_non_exe != deb_non_exe:
        fail(f"IPA/DEB resource file set mismatch: {sorted(expected_non_exe ^ deb_non_exe)}")
    for rel in sorted(expected_non_exe):
        if ipa_hashes[rel] != deb_hashes[rel]:
            fail(f"IPA/DEB resource hash mismatch on {rel}")
    im, dm = ipa_info["macho"], deb_info["macho"]
    if im["uuid"] != dm["uuid"]:
        fail(f"IPA/DEB Mach-O UUID mismatch: {im['uuid']} != {dm['uuid']}")
    if im["dylibs"] != dm["dylibs"] or im["rpaths"] != dm["rpaths"]:
        fail("IPA/DEB Mach-O linkage mismatch")
    if im["segments"] != dm["segments"]:
        fail(f"IPA/DEB Mach-O code/data segment hash mismatch: {im['segments']} != {dm['segments']}")


def verify_checksums(
    dist: Path,
    expected_or_ipa: str | list[str] | tuple[str, ...],
    deb_name: str | None = None,
) -> None:
    if isinstance(expected_or_ipa, (list, tuple)):
        expected_files = list(expected_or_ipa)
    elif deb_name is not None:
        expected_files = [expected_or_ipa, deb_name]
    else:
        expected_files = [expected_or_ipa]

    sums_path = dist / "SHA256SUMS.txt"
    if not sums_path.is_file() or sums_path.is_symlink():
        fail(f"missing {sums_path.name}")
    parsed: dict[str, str] = {}
    for lineno, line in enumerate(sums_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            fail(f"SHA256SUMS.txt line {lineno}: malformed entry")
        digest, raw_name = parts
        if not SHA256_RE.fullmatch(digest):
            fail(f"SHA256SUMS.txt line {lineno}: invalid SHA-256 digest {digest!r}")
        fname = raw_name.strip().lstrip("*")
        if fname in parsed:
            fail(f"SHA256SUMS.txt line {lineno}: duplicate entry for {fname}")
        parsed[fname] = digest
    if sorted(parsed) != sorted(expected_files):
        fail(f"SHA256SUMS.txt file set mismatch: {sorted(parsed)} != {sorted(expected_files)}")
    for fname in expected_files:
        actual = sha256_file(dist / fname)
        if parsed[fname] != actual:
            fail(f"SHA256 mismatch for {fname}: recorded {parsed[fname]}, actual {actual}")


def _check_json_no_b64(obj, where: str = "$") -> list[str]:
    errs: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in AI_B64_KEYS:
                errs.append(f"forbidden base64 key {where}.{k}")
            else:
                errs.extend(_check_json_no_b64(v, f"{where}.{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            errs.extend(_check_json_no_b64(v, f"{where}[{i}]"))
    elif isinstance(obj, str) and "data:image/" in obj:
        errs.append(f"forbidden embedded image data URI at {where}")
    return errs


def verify_public_repo(repo_root: Path, pii_terms: list[str]) -> None:
    base = repo_root.resolve()
    if not base.is_dir():
        fail(f"public repo directory not found: {base}")

    findings: list[str] = []
    walk_paths: list[Path] = []
    for path in sorted(base.rglob("*")):
        rel_parts = path.relative_to(base).parts
        if any(part in PUBLIC_SKIP_DIRS for part in rel_parts) or path.name == ".DS_Store":
            continue
        rel = path.relative_to(base).as_posix()
        if path.is_symlink():
            findings.append(f"{rel}: symlink is forbidden in public distribution repo")
            continue
        if path.is_file():
            walk_paths.append(path)

    for path in walk_paths:
        rel_parts = path.relative_to(base).parts
        rel = path.relative_to(base).as_posix()

        if rel_parts and rel_parts[0] in PRIVATE_SOURCE_TOP_DIRS:
            if rel not in ALLOWED_PUBLIC_GITHUB_FILES:
                findings.append(f"{rel}: private/unallowlisted directory '{rel_parts[0]}' is forbidden in public repo")
        if path.suffix.lower() in PRIVATE_SOURCE_EXTS:
            if rel not in ALLOWED_PUBLIC_SCRIPT_FILES:
                findings.append(f"{rel}: source/build extension '{path.suffix}' is forbidden in public repo")
        if path.name in PRIVATE_FORBIDDEN_FILES:
            findings.append(f"{rel}: forbidden file '{path.name}' in public repo")

        raw = path.read_bytes()
        suffix = path.suffix.lower()
        if suffix == ".png":
            try:
                check_png(raw, None, rel, require_opaque_rgb=False)
            except AssertionError as exc:
                findings.append(str(exc))
            continue

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue

        pii_hits = find_pii_matches(raw, pii_terms, allow_placeholder_users=True)
        if pii_hits:
            findings.append(f"{rel}: PII/secret pattern matched ({', '.join(pii_hits)})")

        if rel in ALLOWED_PUBLIC_GITHUB_FILES:
            if not re.search(r"^\s*contents:\s*read\b", text, flags=re.M):
                findings.append(f"{rel}: public workflow must declare read-only 'contents: read' permissions")
            if re.search(
                r"(?m)^\s*(?:contents|packages|actions|id-token|deployments|security-events|issues|pull-requests|checks|statuses)\s*:\s*write\b|^\s*permissions\s*:\s*write-all\b",
                text,
                flags=re.I,
            ):
                findings.append(f"{rel}: public workflow must not request write permissions")
            if re.search(
                r"\$\{\{\s*secrets\.|SPECTERSCOPE_SOURCE_TOKEN|aaronvstory/SpecterScope(?:\.git\b|/)",
                text,
                flags=re.I,
            ):
                findings.append(f"{rel}: public workflow must not access repository secrets or private source repository")

        if suffix == ".svg":
            try:
                ET.fromstring(text)
            except ET.ParseError as exc:
                findings.append(f"{rel}: invalid SVG XML: {exc}")

        if suffix == ".html":
            if "Content-Security-Policy" not in text or "default-src 'none'" not in text:
                findings.append(f"{rel}: HTML report must enforce strict CSP (default-src 'none')")
            if "<script" in text.lower():
                findings.append(f"{rel}: HTML report must not contain <script> tags")

        if suffix == ".json" and "samples" in rel_parts:
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as exc:
                findings.append(f"{rel}: invalid JSON: {exc}")
            else:
                if path.name.endswith(".ai.json"):
                    for err in _check_json_no_b64(payload):
                        findings.append(f"{rel}: {err}")

        if suffix == ".md":
            stripped_md = re.sub(r"```[\s\S]*?```", "", text)
            targets: list[str] = []
            for m in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", stripped_md):
                targets.append(m.group(1))
            for m in re.finditer(r'src="([^"]+)"', stripped_md):
                targets.append(m.group(1))
            for raw_target in targets:
                head = raw_target.strip().split(None, 1)[0].strip("<>")
                target = head.split("#", 1)[0].strip()
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                resolved = (path.parent / target).resolve()
                if not resolved.is_relative_to(base) or not resolved.exists():
                    findings.append(f"{rel}: broken relative link '{raw_target}'")

    if findings:
        fail("public repo hygiene check failed:\n  - " + "\n  - ".join(findings))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, help="Directory containing built .ipa, optional .deb, and SHA256SUMS.txt")
    parser.add_argument("--version", default="1.0.0", help="Expected semver version (default: 1.0.0)")
    parser.add_argument("--ipa-only", action="store_true", help="Verify IPA-only release (forbids .deb in --dist and SHA256SUMS.txt)")
    parser.add_argument("--check-public-repo", type=Path, help="Audit a public distribution repository checkout")
    args = parser.parse_args()

    if not args.dist and not args.check_public_repo:
        parser.error("provide at least one of --dist or --check-public-repo")

    pii_terms = collect_pii_terms()

    if args.check_public_repo:
        verify_public_repo(args.check_public_repo, pii_terms)
        print(f"VERIFY_PUBLIC_REPO_OK: {args.check_public_repo} (allowlist/PII/PNG/SVG/HTML/JSON/links PASS)")

    if args.dist:
        if not SEMVER_RE.fullmatch(args.version):
            fail(f"invalid semver --version: {args.version!r}")
        ipa_name = f"SpecterScope-{args.version}-unsigned.ipa"
        deb_name = f"{BUNDLE_ID}_{args.version}_{ARCH}.deb"
        ipa_info = verify_ipa(args.dist / ipa_name, args.version, pii_terms)
        if args.ipa_only:
            if any(args.dist.glob("*.deb")):
                fail("--ipa-only set, but unexpected .deb found in --dist")
            verify_checksums(args.dist, [ipa_name])
            print(
                f"VERIFY_IOS_PACKAGES_OK: {ipa_name} "
                f"(ipa-only, id={BUNDLE_ID}, ver={args.version}, arm64 iOS 16+, icons/plist/unsigned/no-PII PASS)"
            )
        else:
            deb_info = verify_deb(args.dist / deb_name, args.version, pii_terms)
            verify_cross_artifact_parity(ipa_info, deb_info)
            verify_checksums(args.dist, [ipa_name, deb_name])
            print(
                f"VERIFY_IOS_PACKAGES_OK: {ipa_name} + {deb_name} "
                f"(id={BUNDLE_ID}, ver={args.version}, arch={ARCH}, arm64 iOS 16+, icons/plist/signing/entitlements/layout/parity/no-PII PASS)"
            )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, subprocess.CalledProcessError, OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
        sys.exit(f"VERIFY_IOS_PACKAGES_FAIL: {exc}")
