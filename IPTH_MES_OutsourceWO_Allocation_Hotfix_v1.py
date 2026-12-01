#!/usr/bin/env python3
"""IPTH MES — Outsource negative-WO allocation regression hotfix v1.0.0.

Run ONLY with current working directory Interplex_MES_BE. Put this updater
in sibling Interplex_MES_FE, then:
    python ../Interplex_MES_FE/IPTH_MES_OutsourceWO_Allocation_Hotfix_v1.py --scan
    python ../Interplex_MES_FE/IPTH_MES_OutsourceWO_Allocation_Hotfix_v1.py --apply
    python ../Interplex_MES_FE/IPTH_MES_OutsourceWO_Allocation_Hotfix_v1.py --verify

The updater changes only the generate_batches() handler of
BE/app/api/v1/endpoints/batchallocation.py. It has no database connectivity,
no migrations, no FE changes, and writes a backup before an atomic file replace.

Compatibility is pinned to the AST of the handler from the 2026-11-23 source
collector. Unrelated edits elsewhere in the file are permitted; edits to this
handler require a new review and a rebased updater.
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

FE = 'Interplex_MES_FE'
BE = 'Interplex_MES_BE'
REL = Path('app/api/v1/endpoints/batchallocation.py')
PATCH_ID = 'IPTH_OUTSOURCE_NEGATIVE_WO_ALLOCATION_V1'
KNOWN_ORIGINAL_SHA256 = '85146da38dab630fe7e02af51d3ff1072c1894907709da9d6bd684e77de8c081'
BEFORE_HANDLER_AST = 'b3dbea677a7dd60d688aae0ea8f8daaa96539bcdf24f4350c93dc91ac3b1d6a7'
AFTER_HANDLER_AST = 'e985719a4dcb3b9acbd2deb82b5b4099d14f955089a2541b4b6e8f293e2868a3'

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


def sha256(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def handler_ast_sha(source: str) -> str:
    tree = ast.parse(source)
    functions = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                 and n.name == 'generate_batches']
    if len(functions) != 1:
        raise ValueError('Expected exactly one top-level async generate_batches handler')
    return sha256(ast.dump(functions[0], include_attributes=False).encode('utf-8'))


def confirms_outsource_init(source: str) -> bool:
    tree = ast.parse(source)
    defs = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
            and n.name == 'initialize_outsource_allocation']
    if len(defs) != 1:
        return False
    body = ast.get_source_segment(source, defs[0]) or ''
    return ('neg_wo_id = -payload.OriginalWO' in body
            and '"model": f"[OS] {ori_model_no}"' in body)


def replace_once(source: str, before: str, after: str, label: str) -> str:
    nl = '\r\n' if '\r\n' in source else '\n'
    before, after = before.replace('\n', nl), after.replace('\n', nl)
    count = source.count(before)
    if count != 1:
        raise ValueError(f'{label}: expected exactly one anchor; found {count}')
    return source.replace(before, after, 1)


def patched_text(source: str) -> str:
    if handler_ast_sha(source) != BEFORE_HANDLER_AST:
        raise ValueError('Handler AST does not match the audited baseline; rebase required')
    if not confirms_outsource_init(source):
        raise ValueError('Outsource initialization contract not found; rebase required')
    result = replace_once(source, OLD_VALIDATION, NEW_VALIDATION, 'negative-WO gate')
    result = replace_once(result, OLD_WO_LOOKUP, NEW_WO_LOOKUP, 'Outsource marker gate')
    # Ensure neither the new nor existing handler contains syntax errors.
    ast.parse(result)
    if handler_ast_sha(result) != AFTER_HANDLER_AST:
        raise ValueError('Result handler AST does not match the reviewed patch')
    return result


def locate() -> tuple[Path, Path]:
    be = Path.cwd().resolve()
    if be.name != BE:
        raise RuntimeError(f'REJECT: run from Backend CWD {BE}, not {be}')
    fe = be.parent / FE
    if not fe.is_dir():
        raise RuntimeError(f'REJECT: missing sibling {FE}')
    if Path(__file__).resolve().parent != fe.resolve():
        raise RuntimeError(f'REJECT: put this updater in the root of {FE}')
    target = be / REL
    if not target.is_file() or target.is_symlink():
        raise RuntimeError(f'REJECT: expected ordinary Backend file at {target}')
    return be, target


def assess(target: Path):
    data = target.read_bytes()
    digest = sha256(data)
    try:
        source = data.decode('utf-8')
        identity = handler_ast_sha(source)
        if not confirms_outsource_init(source):
            return 'UNEXPECTED', digest, identity, None, 'Outsource init contract changed'
        if identity == AFTER_HANDLER_AST:
            return 'ALREADY_APPLIED', digest, identity, None, None
        if identity == BEFORE_HANDLER_AST:
            output = patched_text(source).encode('utf-8')
            return 'PATCH_NEEDED', digest, identity, output, None
        return 'UNEXPECTED', digest, identity, None, 'generate_batches handler differs from supported baseline'
    except (UnicodeDecodeError, ValueError, SyntaxError) as exc:
        return 'UNEXPECTED', digest, None, None, str(exc)


def atomic_write(target: Path, content: bytes):
    previous_mode = stat.S_IMODE(target.stat().st_mode)
    fd, temp_name = tempfile.mkstemp(prefix='.batchallocation.hotfix.', suffix='.py',
                                     dir=str(target.parent))
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temp_name, previous_mode)
        os.replace(temp_name, target)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--scan', action='store_true')
    action.add_argument('--apply', action='store_true')
    action.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    try:
        be, target = locate()
        status, file_sha, handler_sha, output, issue = assess(target)
        print(f'[IPTH MES OUTSOURCE HOTFIX v1.0.0] {status}')
        print(f'Target: {target}')
        print(f'File SHA256: {file_sha}')
        print(f'Handler AST SHA256: {handler_sha}')
        if issue:
            print(f'REJECT: {issue}')
            return 3
        if args.scan:
            print('SCAN PASS: no files changed.' if status != 'UNEXPECTED' else 'SCAN FAILED')
            return 0 if status != 'UNEXPECTED' else 3
        if args.verify:
            if status != 'ALREADY_APPLIED':
                print('VERIFY FAIL: patch not applied (or source is not supported).')
                return 4
            print('VERIFY PASS: correct patched handler; no DB or FE changes.')
            return 0
        if status == 'ALREADY_APPLIED':
            print('APPLY NO-OP: hotfix already present.')
            return 0
        if status != 'PATCH_NEEDED' or output is None:
            print('REJECT: no changes written.')
            return 3
        # Re-check just before modifying to avoid overwriting unrelated edits.
        if sha256(target.read_bytes()) != file_sha:
            raise RuntimeError('Source changed during update; no modifications written')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        dest = be / '.ipth_updater_backups' / f'{PATCH_ID}_{stamp}_{file_sha[:12]}'
        dest.mkdir(parents=True, exist_ok=False)
        backup = dest / 'batchallocation.py'
        shutil.copy2(target, backup)
        if sha256(backup.read_bytes()) != file_sha:
            raise RuntimeError('Backup hash mismatch; original file unchanged')
        manifest = {
            'patch': PATCH_ID, 'backup_source': str(target),
            'backup_file': str(backup), 'original_sha256': file_sha,
            'new_sha256': sha256(output),
            'collected_snapshot_sha256': KNOWN_ORIGINAL_SHA256,
            'generated_utc': stamp,
        }
        (dest / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        atomic_write(target, output)
        after, new_sha, _, _, verify_issue = assess(target)
        if after != 'ALREADY_APPLIED' or verify_issue:
            # Unexpected write verification failure: recover original bytes.
            atomic_write(target, backup.read_bytes())
            raise RuntimeError('Post-write verification failed; original restored from backup')
        print(f'APPLY PASS: patched Backend handler. SHA256={new_sha}')
        print(f'Backup: {backup}')
        print('NEXT: restart Backend and test a valid Outsource negative WO.')
        return 0
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 5


if __name__ == '__main__':
    sys.exit(main())
