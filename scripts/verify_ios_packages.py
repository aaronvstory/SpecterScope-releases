#!/usr/bin/env python3
"""Verify SpecterScope release packages (.ipa / RootHide .deb) and public repo hygiene.

Standalone stdlib-only verifier for aaronvstory/SpecterScope-releases:
- Release package mode (--dist): checks exact package identity, semver version,
  architecture, Info.plist, icon assets and PNG metadata cleanliness, arm64 iOS
  Mach-O executable, public-API linkage, signing state, safe archive extraction,
  RootHide ./Applications/ layout, root/root tar ownership, maintainer script
  syntax (sh -n), SHA256SUMS.txt integrity, and zero PII/secret leaks.
- Public repository mode (--check-public-repo): enforces exact-path public
  boundary rules (allowlisting only .github/workflows/verify-release.yml and
  scripts/verify_ios_packages.py), read-only workflow invariants, zero symlinks,
  clean PNG metadata, valid SVG XML, strict zero-JS HTML CSP, valid sample JSON
  with zero base64 image payloads, valid relative Markdown links, and zero PII.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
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
import tempfile
import xml.etree.ElementTree as ET
import zipfile

BUNDLE_ID = "com.specterscope.harness"
DISPLAY_NAME = "SpecterScope"
APP_NAME = "SpecterScope.app"
EXECUTABLE = "SpecterScope"
LEGACY_APP_NAME = "CaptureIntegrity.app"
ARCH = "iphoneos-arm64e"

MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C
MH_EXECUTE = 2
LC_LOAD_DYLIB = 0xC
LC_LOAD_WEAK_DYLIB = 0x80000018
LC_CODE_SIGNATURE = 0x1D
LC_BUILD_VERSION = 0x32
PLATFORM_IOS = 2

SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PNG_META_CHUNKS = frozenset({"tEXt", "iTXt", "zTXt", "eXIf"})

BANNED_PATHS = (
    ".ds_store",
    "__macosx",
    ".swift",
    ".py",
    "sample_capture.json",
    "embedded.mobileprovision",
)
BANNED_FRAMEWORKS = (
    "WebKit",
    "PrivateFrameworks",
    "SwiftUICore",
)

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


def parse_macho(data: bytes) -> dict:
    if len(data) < 32:
        fail("Mach-O binary truncated")
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, _ = struct.unpack_from("<IIIIIIII", data, 0)
    if magic != MH_MAGIC_64:
        fail(f"unexpected Mach-O magic: {hex(magic)} (expected 64-bit thin arm64)")
    if cputype != CPU_TYPE_ARM64:
        fail(f"unexpected Mach-O cputype: {hex(cputype)} (expected arm64)")
    if filetype != MH_EXECUTE:
        fail(f"unexpected Mach-O filetype: {filetype} (expected MH_EXECUTE)")
    if 32 + sizeofcmds > len(data):
        fail("Mach-O load commands exceed file length")

    offset = 32
    end_cmds = 32 + sizeofcmds
    dylibs: list[tuple[str, bool]] = []
    has_codesig = False
    platform = None
    minos = None
    for _ in range(ncmds):
        if offset + 8 > end_cmds:
            fail("corrupt Mach-O load commands")
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmdsize < 8 or offset + cmdsize > end_cmds:
            fail(f"invalid Mach-O load command size: {cmdsize}")
        if cmd in (LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB):
            if cmdsize < 12:
                fail("truncated LC_LOAD_DYLIB command")
            name_off = struct.unpack_from("<I", data, offset + 8)[0]
            if name_off >= cmdsize:
                fail("invalid LC_LOAD_DYLIB name offset")
            raw = data[offset + name_off : offset + cmdsize].split(b"\x00", 1)[0]
            dylibs.append((raw.decode("utf-8", errors="replace"), cmd == LC_LOAD_WEAK_DYLIB))
        elif cmd == LC_CODE_SIGNATURE:
            has_codesig = True
        elif cmd == LC_BUILD_VERSION:
            if cmdsize < 24:
                fail("truncated LC_BUILD_VERSION command")
            platform, minos_raw, _sdk, _ntools = struct.unpack_from("<IIII", data, offset + 8)
            minos = f"{(minos_raw >> 16) & 0xFFFF}.{(minos_raw >> 8) & 0xFF}"
        offset += cmdsize

    return {
        "cputype": cputype,
        "cpusubtype": cpusubtype,
        "platform": platform,
        "minos": minos,
        "dylibs": dylibs,
        "has_codesig": has_codesig,
    }


def check_macho(path: Path, *, expect_signed: bool, label: str) -> dict:
    info = parse_macho(path.read_bytes())
    if info["platform"] != PLATFORM_IOS:
        fail(f"{label}: expected PLATFORM_IOS (2), got {info['platform']}")
    if info["minos"] != "16.0":
        fail(f"{label}: expected minos 16.0, got {info['minos']}")
    if expect_signed and not info["has_codesig"]:
        fail(f"{label}: expected LC_CODE_SIGNATURE on RootHide .deb executable")
    if not expect_signed and info["has_codesig"]:
        fail(f"{label}: unexpected LC_CODE_SIGNATURE on unsigned .ipa executable")

    for dylib, is_weak in info["dylibs"]:
        if not (dylib.startswith("/System/Library/Frameworks/") or dylib.startswith("/usr/lib/")):
            fail(f"{label}: unexpected non-system dylib dependency: {dylib}")
        for banned in BANNED_FRAMEWORKS:
            if banned in dylib and not is_weak:
                fail(f"{label}: forbidden strong framework dependency: {dylib}")
    return info


def check_info_plist(raw: bytes, version: str, label: str) -> dict:
    pl = plistlib.loads(raw)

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
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleDisplayName": DISPLAY_NAME,
        "CFBundleName": DISPLAY_NAME,
        "CFBundleExecutable": EXECUTABLE,
        "CFBundleShortVersionString": version,
        "CFBundlePackageType": "APPL",
        "LSRequiresIPhoneOS": True,
        "MinimumOSVersion": "16.0",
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


def inspect_png(data: bytes, expected: tuple[int, int] | None, label: str) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        fail(f"{label}: invalid PNG header")
    dims = struct.unpack(">II", data[16:24])
    if expected and dims != expected:
        fail(f"{label}: expected PNG size {expected}, got {dims}")

    pos = 8
    meta_chunks: list[str] = []
    saw_iend = False
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8].decode("ascii", errors="replace")
        next_pos = pos + 12 + length
        if next_pos > len(data):
            fail(f"{label}: truncated PNG chunk {ctype}")
        if ctype in PNG_META_CHUNKS:
            meta_chunks.append(ctype)
        if ctype == "IEND":
            saw_iend = True
            break
        pos = next_pos
    if not saw_iend:
        fail(f"{label}: PNG missing IEND chunk")
    if meta_chunks:
        fail(f"{label}: PNG contains forbidden metadata chunks: {', '.join(sorted(set(meta_chunks)))}")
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
        (
            "private_ipv4",
            rb"\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
            rb"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
            rb"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})\b",
        ),
        ("tailscale_dns", rb"[A-Za-z0-9._-]+\.ts\.net\b"),
        ("apple_udid", rb"\b0000[0-9A-Fa-f]{4}-[0-9A-Fa-f]{16}\b"),
        ("gh_token", rb"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}\b"),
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


def verify_app_bundle(app_dir: Path, version: str, *, expect_signed: bool, label: str, pii_terms: list[str]) -> None:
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
    check_macho(exe, expect_signed=expect_signed, label=label)

    # Verify icons (either Xcode-compiled Assets.car or explicit AppIcon PNG set).
    has_car = (app_dir / "Assets.car").is_file() and (app_dir / "Assets.car").stat().st_size > 0
    icon_60_2x = app_dir / "AppIcon60x60@2x.png"
    icon_60_3x = app_dir / "AppIcon60x60@3x.png"
    icon_1024 = app_dir / "AppIcon1024x1024.png"
    if not has_car:
        for p, dims in ((icon_60_2x, (120, 120)), (icon_60_3x, (180, 180)), (icon_1024, (1024, 1024))):
            if not p.is_file() or p.is_symlink():
                fail(f"{label}: missing icon file {p.name} (and no Assets.car)")
            inspect_png(p.read_bytes(), dims, f"{label}:{p.name}")

    for f in sorted(app_dir.rglob("*")):
        if f.is_symlink():
            fail(f"{label}: forbidden symlink in app bundle: {f.relative_to(app_dir).as_posix()}")
        if not f.is_file():
            continue
        rel = f.relative_to(app_dir).as_posix().lower()
        for bad in BANNED_PATHS:
            if rel.endswith(bad) or f"/{bad}" in f"/{rel}":
                fail(f"{label}: forbidden file in app bundle: {rel}")
        if not expect_signed and rel.startswith("_codesignature/"):
            fail(f"{label}: unexpected _CodeSignature in unsigned IPA")
        raw = f.read_bytes()
        if f.suffix.lower() == ".png":
            inspect_png(raw, None, f"{label}:{rel}")
        elif f.suffix.lower() != ".car":
            scan_bytes_for_pii(raw, f"{label}:{rel}", pii_terms)


def safe_extract_ipa(zf: zipfile.ZipFile, dest: Path, prefix: str, pii_terms: list[str]) -> None:
    dest_resolved = dest.resolve()
    infos = zf.infolist()
    if not infos:
        fail("IPA archive is empty")
    for info in infos:
        name = info.filename
        if "\\" in name or name.startswith("/"):
            fail(f"unsafe IPA entry path: {name}")
        parts = PurePosixPath(name).parts
        if ".." in parts:
            fail(f"zip-slip path traversal in IPA entry: {name}")
        if not (name == "Payload/" or name == prefix or name.startswith(prefix)):
            fail(f"unexpected IPA path outside {prefix}: {name}")
        mode = info.external_attr >> 16
        file_type = stat.S_IFMT(mode)
        if file_type == stat.S_IFLNK:
            fail(f"forbidden symlink in IPA archive: {name}")
        if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
            fail(f"unsupported special file mode {oct(mode)} in IPA archive: {name}")
        scan_bytes_for_pii(name.encode("utf-8"), f"ipa:entry:{name}", pii_terms)

        target = (dest_resolved / name).resolve()
        if not target.is_relative_to(dest_resolved):
            fail(f"extracted IPA path escapes target directory: {name}")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                dst.write(src.read())


def verify_ipa(ipa_path: Path, version: str, pii_terms: list[str]) -> None:
    if not ipa_path.is_file() or ipa_path.is_symlink():
        fail(f"missing IPA: {ipa_path}")
    with zipfile.ZipFile(ipa_path, "r") as zf:
        prefix = f"Payload/{APP_NAME}/"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            safe_extract_ipa(zf, tmp_path, prefix, pii_terms)
            verify_app_bundle(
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


def verify_deb(deb_path: Path, version: str, pii_terms: list[str]) -> None:
    if not deb_path.is_file() or deb_path.is_symlink():
        fail(f"missing DEB: {deb_path}")

    fields = subprocess.check_output(["dpkg-deb", "-f", str(deb_path)], text=True)
    meta = parse_deb_control(fields)
    for k, want in (("Package", BUNDLE_ID), ("Version", version), ("Architecture", ARCH)):
        if meta.get(k) != want:
            fail(f"deb control {k}={meta.get(k)!r}, expected {want!r}")
    if "firmware (>= 16.0)" not in meta.get("Depends", ""):
        fail(f"deb control missing firmware (>= 16.0): {meta.get('Depends')!r}")
    if not re.fullmatch(r"[1-9][0-9]*", meta.get("Installed-Size", "")):
        fail(f"deb control invalid Installed-Size: {meta.get('Installed-Size')!r}")
    if "__VERSION__" in fields or "__INSTALLED_SIZE__" in fields:
        fail("deb control contains unexpanded template placeholder")
    scan_bytes_for_pii(fields.encode("utf-8"), "deb:control", pii_terms)

    listing = subprocess.check_output(["dpkg-deb", "-c", str(deb_path)], text=True)
    scan_bytes_for_pii(listing.encode("utf-8"), "deb:listing", pii_terms)
    saw_app_exe = False
    allowed_roots = {".", "./", "./Applications", "./Applications/", f"./Applications/{APP_NAME}", f"./Applications/{APP_NAME}/"}
    app_prefix = f"./Applications/{APP_NAME}/"
    for line in listing.splitlines():
        if not line.strip():
            continue
        parts = line.split(None, 5)
        if len(parts) < 6:
            fail(f"unparseable deb tar listing line: {line!r}")
        mode, owner, entry = parts[0], parts[1], parts[5]
        if not mode or mode[0] not in ("-", "d"):
            fail(f"deb tar entry has forbidden file type '{mode}' on {entry}")
        if owner != "root/root":
            fail(f"deb tar entry has non-root owner '{owner}' on {entry} (build-host PII risk)")
        if ".." in PurePosixPath(entry).parts:
            fail(f"deb tar entry has path traversal: {entry}")
        if entry in ("./var", "./var/") or entry.startswith("./var/jb"):
            fail(f"deb contains forbidden rootless /var/jb prefix in RootHide iphoneos-arm64e package: {entry}")
        if LEGACY_APP_NAME in entry:
            fail(f"deb contains forbidden legacy bundle path: {entry}")
        if entry not in allowed_roots and not entry.startswith(app_prefix):
            fail(f"deb contains unexpected path outside ./Applications/{APP_NAME}/: {entry}")
        if entry == f"./Applications/{APP_NAME}/{EXECUTABLE}":
            saw_app_exe = True
    if not saw_app_exe:
        fail(f"deb missing ./Applications/{APP_NAME}/{EXECUTABLE}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        ctrl_dir = tmp_path / "DEBIAN"
        data_dir = tmp_path / "data"
        subprocess.run(["dpkg-deb", "-e", str(deb_path), str(ctrl_dir)], check=True)
        subprocess.run(["dpkg-deb", "-x", str(deb_path), str(data_dir)], check=True)

        for script_name in ("postinst", "prerm", "postrm"):
            sp = ctrl_dir / script_name
            if not sp.is_file() or sp.is_symlink():
                fail(f"deb missing DEBIAN/{script_name}")
            if not os.access(sp, os.X_OK):
                fail(f"deb DEBIAN/{script_name} is not executable")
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
            scan_bytes_for_pii(text.encode("utf-8"), f"deb:DEBIAN/{script_name}", pii_terms)
            syntax = subprocess.run(["sh", "-n", str(sp)], capture_output=True, text=True)
            if syntax.returncode != 0:
                fail(f"deb DEBIAN/{script_name} failed sh -n syntax check: {syntax.stderr.strip()}")

        app_dir = data_dir / "Applications" / APP_NAME
        verify_app_bundle(app_dir, version, expect_signed=True, label="DEB", pii_terms=pii_terms)

        if sys.platform == "darwin":
            subprocess.run(["codesign", "--verify", "--strict", "--deep", str(app_dir)], check=True)
            dv = subprocess.check_output(["codesign", "-dv", str(app_dir)], stderr=subprocess.STDOUT, text=True)
            if "flags=0x2(adhoc)" not in dv:
                fail(f"deb app missing flags=0x2(adhoc): {dv}")


def verify_checksums(dist: Path, expected_files: list[str]) -> None:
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
    repo_files: set[str] = set()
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
            repo_files.add(rel)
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
                inspect_png(raw, None, rel)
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
            if re.search(r"\$\{\{\s*secrets\.|SPECTERSCOPE_SOURCE_TOKEN|aaronvstory/SpecterScope(?:\.git\b|/)", text, flags=re.I):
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
        verify_ipa(args.dist / ipa_name, args.version, pii_terms)
        if args.ipa_only:
            if any(args.dist.glob("*.deb")):
                fail("--ipa-only set, but unexpected .deb found in --dist")
            verify_checksums(args.dist, [ipa_name])
            print(
                f"VERIFY_IOS_PACKAGES_OK: {ipa_name} "
                f"(ipa-only, id={BUNDLE_ID}, ver={args.version}, arm64 iOS 16+, icons/plist/unsigned/no-PII PASS)"
            )
        else:
            verify_deb(args.dist / deb_name, args.version, pii_terms)
            verify_checksums(args.dist, [ipa_name, deb_name])
            print(
                f"VERIFY_IOS_PACKAGES_OK: {ipa_name} + {deb_name} "
                f"(id={BUNDLE_ID}, ver={args.version}, arch={ARCH}, arm64 iOS 16+, icons/plist/signing/layout/no-PII PASS)"
            )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, subprocess.CalledProcessError, OSError, zipfile.BadZipFile) as exc:
        sys.exit(f"VERIFY_IOS_PACKAGES_FAIL: {exc}")
