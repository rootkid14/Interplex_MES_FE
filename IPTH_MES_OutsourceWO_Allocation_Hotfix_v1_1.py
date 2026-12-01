#!/usr/bin/env python3
"""IPTH MES — Outsource negative WO allocation hotfix v1.1 (SHA-based).

Execute FROM Interplex_MES_BE, file stored in sibling Interplex_MES_FE:
 python ../Interplex_MES_FE/IPTH_MES_OutsourceWO_Allocation_Hotfix_v1_1.py --scan
 python ../Interplex_MES_FE/IPTH_MES_OutsourceWO_Allocation_Hotfix_v1_1.py --apply
 python ../Interplex_MES_FE/IPTH_MES_OutsourceWO_Allocation_Hotfix_v1_1.py --verify

Fixes v1.0.0 bug: AST hash from different Python environments can differ.
Requires byte-for-byte match of audited input source SHA256; never patches unknown files.
Does NOT read/write database or change frontend files.
"""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

FE = "Interplex_MES_FE"
BE = "Interplex_MES_BE"
TARGET_REL = Path("app/api/v1/endpoints/batchallocation.py")
PATCH_ID = "IPTH_OUTSOURCE_NEGATIVE_WO_ALLOCATION_V1_1"
# Captured from source ZIP 2026-11-23. This EXACT digest was reported by user.
BEFORE_SHA256 = "85146da38dab630fe7e02af51d3ff1072c1894907709da9d6bd684e77de8c081"
# Produced by the reviewed two-anchor hotfix on the exact BEFORE file.
AFTER_SHA256 = "84a9c2a3880a018441ca456bcc75db194b28243758f79805946ce43b66e2bf5d"

OLD_VALIDATION = """        if int(payload.WO) <= 0:
            raise ReworkError('ALLOC_BAD_WO', 'WO phải > 0.')"""
NEW_VALIDATION = """        # OUTSOURCE NEGATIVE WO: /outsource/init creates -OriginalWO.
        # Keep positive WO behavior unchanged; zero is always invalid.
        wo_number = int(payload.WO)
        if wo_number == 0:
            raise ReworkError('ALLOC_BAD_WO', 'WO không được bằng 0.')
        if wo_number < 0 and source != 'NORMAL':
            raise ReworkError('ALLOC_BAD_SOURCE',
                              'WO Outsource chỉ được cấp phát bằng Source NORMAL.')"""
OLD_WO_LOOKUP = """        wo_record = db.query(DBMasterWOLog).filter(DBMasterWOLog.WO == payload.WO).first()
        if wo_record is None:
            raise ReworkError('ALLOC_WO_NOT_FOUND', 'WO không tồn tại.')"""
NEW_WO_LOOKUP = """        wo_record = db.query(DBMasterWOLog).filter(DBMasterWOLog.WO == payload.WO).first()
        if wo_record is None:
            raise ReworkError('ALLOC_WO_NOT_FOUND', 'WO không tồn tại.')
        # A negative integer alone is not evidence of an initialized Outsource.
        # The existing /outsource/init writes this marker to Master_WO_Log.ModelNO.
        if wo_number < 0:
            model_no = str(wo_record.ModelNO or '').strip()
            if not model_no.startswith('[OS] '):
                raise ReworkError('ALLOC_INVALID_OUTSOURCE_WO',
                                  'WO âm không phải lệnh Outsource đã khởi tạo hợp lệ.')"""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def locate() -> Path:
    be = Path.cwd().resolve()
    if be.name != BE:
        raise RuntimeError(f"REJECT: execute from Backend CWD named {BE}; current: {be}")
    fe = be.parent / FE
    if not fe.is_dir() or Path(__file__).resolve().parent != fe.resolve():
        raise RuntimeError(f"REJECT: place updater in sibling {FE}")
    target = be / TARGET_REL
    if not target.is_file() or target.is_symlink():
        raise RuntimeError(f"REJECT: target absent or symlink: {target}")
    return target


def substitute_exactly_once(source: str, before: str, after: str, label: str) -> str:
    nl = "\r\n" if "\r\n" in source else "\n"
    before = before.replace("\n", nl)
    after = after.replace("\n", nl)
    if source.count(before) != 1:
        raise ValueError(f"REJECT: {label} anchor count != 1")
    return source.replace(before, after, 1)


def generate_patched_bytes(original: bytes) -> bytes:
    if sha256(original) != BEFORE_SHA256:
        raise ValueError("REJECT: source is not the exact audited baseline")
    source = original.decode("utf-8")
    # Syntax checks are cross-Python (no ast.dump fingerprint used).
    ast.parse(source)
    source = substitute_exactly_once(source, OLD_VALIDATION, NEW_VALIDATION, "WO validation")
    source = substitute_exactly_once(source, OLD_WO_LOOKUP, NEW_WO_LOOKUP, "WO lookup")
    ast.parse(source)
    result = source.encode("utf-8")
    if sha256(result) != AFTER_SHA256:
        raise ValueError("REJECT: resulting source does not match reviewed patched SHA256")
    return result


def assess(contents: bytes) -> str:
    current_sha = sha256(contents)
    if current_sha == AFTER_SHA256:
        return "ALREADY_APPLIED"
    if current_sha == BEFORE_SHA256:
        try:
            generate_patched_bytes(contents)
        except (ValueError, UnicodeDecodeError, SyntaxError) as exc:
            raise RuntimeError(f"REJECT: cannot safely patch audited source: {exc}") from exc
        return "PATCH_NEEDED"
    return "UNEXPECTED"


def atomic_replace(path: Path, contents: bytes) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    handle, temporary = tempfile.mkstemp(prefix=".batchallocation.outsource_v1_1.", suffix=".py", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--scan", action="store_true")
    group.add_argument("--apply", action="store_true")
    group.add_argument("--verify", action="store_true")
    args = p.parse_args()
    try:
        target = locate()
        initial = target.read_bytes()
        initial_sha = sha256(initial)
        status = assess(initial)
        print(f"[IPTH MES OUTSOURCE HOTFIX v1.1.0] {status}")
        print(f"Target: {target}")
        print(f"File SHA256: {initial_sha}")
        if status == "UNEXPECTED":
            print("REJECT: file is neither reviewed original nor reviewed patched version; NO CHANGES")
            return 3
        if args.scan:
            print("SCAN PASS: SHA-matched baseline. No file changes.")
            return 0
        if args.verify:
            if status != "ALREADY_APPLIED":
                print("VERIFY FAIL: hotfix not applied")
                return 4
            print("VERIFY PASS: patched source matches reviewed SHA256")
            return 0
        if status == "ALREADY_APPLIED":
            print("APPLY NO-OP: already patched")
            return 0
        output = generate_patched_bytes(initial)
        # Refuse TOCTOU changes before writing.
        if sha256(target.read_bytes()) != initial_sha:
            raise RuntimeError("Source changed during updater run; nothing written")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        folder = target.parents[4] / ".ipth_updater_backups" / f"{PATCH_ID}_{stamp}_{initial_sha[:12]}"
        folder.mkdir(parents=True, exist_ok=False)
        backup = folder / "batchallocation.py"
        shutil.copy2(target, backup)
        if sha256(backup.read_bytes()) != initial_sha:
            raise RuntimeError("Backup SHA mismatch; no file changes")
        manifest = {"patch": PATCH_ID, "target": str(target), "backup": str(backup),
                    "before_sha256": BEFORE_SHA256, "after_sha256": AFTER_SHA256,
                    "timestamp_utc": stamp, "database_changes": False}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if sha256(target.read_bytes()) != initial_sha:
            raise RuntimeError("Source changed after backup; nothing written")
        try:
            atomic_replace(target, output)
            if assess(target.read_bytes()) != "ALREADY_APPLIED":
                raise RuntimeError("Post-write SHA verification failed")
        except Exception:
            atomic_replace(target, backup.read_bytes())
            raise
        print(f"APPLY PASS: {AFTER_SHA256}")
        print(f"Backup: {backup}")
        print("NEXT: run --verify and restart Backend; test Outsource allocation")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())
