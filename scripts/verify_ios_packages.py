#!/usr/bin/env python3
"""Verify SpecterScope unsigned .ipa and RootHide Sileo .deb artifacts.

Checks exact package identity, version, architecture, Info.plist, icon assets,
arm64 iOS Mach-O executable, public-API linkage, signing state, RootHide layout,
root/root tar ownership, SHA256SUMS.txt, and zero PII/source leaks.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import os
from pathlib import Path
import plistlib
import re
import socket
import struct
import subprocess
import sys
import tempfile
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

    offset = 32
    dylibs: list[tuple[str, bool]] = []
    has_codesig = False
    platform = None
    minos = None
    for _ in range(ncmds):
        if offset + 8 > len(data):
            fail("corrupt Mach-O load commands")
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmd in (LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB):
            name_off = struct.unpack_from("<I", data, offset + 8)[0]
            raw = data[offset + name_off : offset + cmdsize].split(b"\x00", 1)[0]
            dylibs.append((raw.decode("utf-8", errors="replace"), cmd == LC_LOAD_WEAK_DYLIB))
        elif cmd == LC_CODE_SIGNATURE:
            has_codesig = True
        elif cmd == LC_BUILD_VERSION:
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


def check_png_dims(data: bytes, expected: tuple[int, int] | None, label: str) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        fail(f"{label}: invalid PNG header")
    dims = struct.unpack(">II", data[16:24])
    if expected and dims != expected:
        fail(f"{label}: expected PNG size {expected}, got {dims}")
    return dims


def collect_pii_terms() -> list[str]:
    ignored = {"dev", "root", "localhost", "user", "pcuser", "mac", "host", "runner", "admin", "runneradmin"}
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


def scan_bytes_for_pii(blob: bytes, label: str, dynamic_terms: list[str]) -> None:
    patterns = [
        ("mac_home_path", rb"/Users/[A-Za-z0-9._-]{2,}"),
        ("win_home_path", rb"[A-Za-z]:[/\\]+Users[/\\]+[^/\\\s\"'<>]{2,}"),
        ("private_lan_ip", rb"\b192\.168\.\d{1,3}\.\d{1,3}\b"),
        ("tailscale_dns", rb"[A-Za-z0-9._-]+\.ts\.net\b"),
        ("gh_token", rb"\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{20,}\b"),
    ]
    for name, pat in patterns:
        if re.search(pat, blob, flags=re.I):
            fail(f"{label}: PII pattern matched ({name})")
    lower = blob.lower()
    for idx, term in enumerate(dynamic_terms):
        needle = term.lower().encode("utf-8")
        # Require non-alphanumeric boundaries to avoid random binary/symbol collisions.
        if re.search(rb"(?<![a-z0-9])" + re.escape(needle) + rb"(?![a-z0-9])", lower):
            fail(f"{label}: host PII term matched (dynamic_term[{idx}])")


def verify_app_bundle(app_dir: Path, version: str, *, expect_signed: bool, label: str, pii_terms: list[str]) -> None:
    exe = app_dir / EXECUTABLE
    plist_path = app_dir / "Info.plist"
    pkginfo = app_dir / "PkgInfo"
    if not exe.is_file():
        fail(f"{label}: missing executable {EXECUTABLE}")
    if not plist_path.is_file():
        fail(f"{label}: missing Info.plist")
    if not pkginfo.is_file() or pkginfo.read_bytes() != b"APPL????":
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
            if not p.is_file():
                fail(f"{label}: missing icon file {p.name} (and no Assets.car)")
            check_png_dims(p.read_bytes(), dims, f"{label}:{p.name}")

    for f in app_dir.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(app_dir).as_posix().lower()
        for bad in BANNED_PATHS:
            if rel.endswith(bad) or f"/{bad}" in f"/{rel}":
                fail(f"{label}: forbidden file in app bundle: {rel}")
        if not expect_signed and rel.startswith("_codesignature/"):
            fail(f"{label}: unexpected _CodeSignature in unsigned IPA")
        # Scan text/plist/executable strings for PII (skip compressed PNG binary pixels).
        if f.suffix.lower() not in (".png", ".car"):
            scan_bytes_for_pii(f.read_bytes(), f"{label}:{rel}", pii_terms)


def verify_ipa(ipa_path: Path, version: str, pii_terms: list[str]) -> None:
    if not ipa_path.is_file():
        fail(f"missing IPA: {ipa_path}")
    with zipfile.ZipFile(ipa_path, "r") as zf:
        names = zf.namelist()
        if not names:
            fail("IPA archive is empty")
        prefix = f"Payload/{APP_NAME}/"
        for name in names:
            if not (name == "Payload/" or name == prefix or name.startswith(prefix)):
                fail(f"unexpected IPA path outside {prefix}: {name}")
            scan_bytes_for_pii(name.encode("utf-8"), f"ipa:entry:{name}", pii_terms)
        with tempfile.TemporaryDirectory() as tmp:
            zf.extractall(tmp)
            verify_app_bundle(Path(tmp) / "Payload" / APP_NAME, version, expect_signed=False, label="IPA", pii_terms=pii_terms)


def verify_deb(deb_path: Path, version: str, pii_terms: list[str]) -> None:
    if not deb_path.is_file():
        fail(f"missing .deb: {deb_path}")

    fields = subprocess.check_output(
        ["dpkg-deb", "-f", str(deb_path), "Package", "Name", "Version", "Architecture", "Depends", "Installed-Size", "SileoDepiction", "Icon"],
        text=True,
    )
    meta = {}
    for line in fields.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()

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
    if "__VERSION__" in fields or "__INSTALLED_SIZE__" in fields:
        fail("deb control contains unexpanded template placeholder")
    scan_bytes_for_pii(fields.encode("utf-8"), "deb:control", pii_terms)

    listing = subprocess.check_output(["dpkg-deb", "-c", str(deb_path)], text=True)
    scan_bytes_for_pii(listing.encode("utf-8"), "deb:listing", pii_terms)
    saw_app_exe = False
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) < 6:
            continue
        owner = parts[1]
        entry = parts[5]
        if owner != "root/root":
            fail(f"deb tar entry has non-root owner '{owner}' on {entry} (build-host PII risk)")
        if entry.startswith("./var/jb/"):
            fail(f"deb contains forbidden rootless /var/jb prefix in RootHide iphoneos-arm64e package: {entry}")
        if LEGACY_APP_NAME in entry:
            fail(f"deb contains forbidden legacy bundle path: {entry}")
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
            if not sp.is_file():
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

        app_dir = data_dir / "Applications" / APP_NAME
        verify_app_bundle(app_dir, version, expect_signed=True, label="DEB", pii_terms=pii_terms)

        if sys.platform == "darwin":
            subprocess.run(["codesign", "--verify", "--strict", "--deep", str(app_dir)], check=True)
            dv = subprocess.check_output(["codesign", "-dv", str(app_dir)], stderr=subprocess.STDOUT, text=True)
            if "flags=0x2(adhoc)" not in dv:
                fail(f"deb app missing flags=0x2(adhoc): {dv}")


def verify_checksums(dist: Path, ipa_name: str, deb_name: str) -> None:
    sums_path = dist / "SHA256SUMS.txt"
    if not sums_path.is_file():
        fail(f"missing {sums_path.name}")
    parsed = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, fname = line.split(None, 1)
        parsed[fname.lstrip("*")] = digest
    expected_files = [ipa_name, deb_name]
    if sorted(parsed) != sorted(expected_files):
        fail(f"SHA256SUMS.txt file set mismatch: {sorted(parsed)} != {sorted(expected_files)}")
    for fname in expected_files:
        actual = sha256_file(dist / fname)
        if parsed[fname] != actual:
            fail(f"SHA256 mismatch for {fname}: recorded {parsed[fname]}, actual {actual}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, required=True, help="Directory containing built .ipa, .deb, and SHA256SUMS.txt")
    parser.add_argument("--version", default="1.0.0", help="Expected semver version (default: 1.0.0)")
    args = parser.parse_args()

    ipa_name = f"SpecterScope-{args.version}-unsigned.ipa"
    deb_name = f"{BUNDLE_ID}_{args.version}_{ARCH}.deb"
    pii_terms = collect_pii_terms()

    verify_ipa(args.dist / ipa_name, args.version, pii_terms)
    verify_deb(args.dist / deb_name, args.version, pii_terms)
    verify_checksums(args.dist, ipa_name, deb_name)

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
