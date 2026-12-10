#!/usr/bin/env python3
"""IPTH MES BOM Change source collector v0.1 (strict read-only, no database).

Run from Interplex_MES_BE:
    python ../Interplex_MES_FE/IPTH_MES_BOMChange_SourceCollector_v0_1.py --scan
    python ../Interplex_MES_FE/IPTH_MES_BOMChange_SourceCollector_v0_1.py --collect

The output contains SOURCE CODE: inspect for hard-coded secrets before sharing.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

PATHS = [
    'Interplex_MES_FE/src/components/dashboard/ECNCard.jsx',
    'Interplex_MES_FE/src/components/dashboard/DashboardStats.jsx',
    'Interplex_MES_FE/src/pages/BomConfig.jsx',
    'Interplex_MES_FE/src/store/ModelConfigStore.js',
    'Interplex_MES_FE/src/api/modelconfigApi.js',
    'Interplex_MES_FE/src/api/dashboardAPI.js',
    'Interplex_MES_FE/src/api/bomAPI.js',
    'Interplex_MES_FE/src/components/common/ActionButton.jsx',
    'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py',
    'Interplex_MES_BE/app/api/v1/endpoints/dashboardstreaming.py',
    'Interplex_MES_BE/app/api/v1/endpoints/bom.py',
    'Interplex_MES_BE/app/api/v1/api.py',
    'Interplex_MES_BE/app/main.py',
    'Interplex_MES_BE/app/schemas/modelconfigs.py',
    'Interplex_MES_BE/app/models/legacy/modelconfigs.py',
    'Interplex_MES_BE/app/services/ecn_workflow.py',
]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    ops=parser.add_mutually_exclusive_group(required=True)
    ops.add_argument('--scan',action='store_true')
    ops.add_argument('--collect',action='store_true')
    parser.add_argument('--output-dir',type=Path,default=Path.home()/'Downloads')
    args=parser.parse_args()
    be=Path.cwd().resolve()
    if be.name!='Interplex_MES_BE' or not (be.parent/'Interplex_MES_FE').is_dir():
        parser.error('Run from the sibling Interplex_MES_BE working directory')
    project=be.parent
    entries=[]
    for rel in PATHS:
        f=(project/rel).resolve()
        if not f.is_relative_to(project.resolve()) or f.is_symlink():
            parser.error('Unsafe/symlink source: '+rel)
        if not f.is_file():
            entries.append({'path':rel,'status':'MISSING'})
            print('[MISSING]',rel)
            continue
        raw=f.read_bytes()
        entries.append({'path':rel,'status':'FOUND','size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
        print(f'[FOUND] {len(raw):>8} B  {rel}')
    if args.scan:
        print('[SCAN ONLY] No files changed. Source missing count:',sum(x['status']=='MISSING' for x in entries))
        return 0
    args.output_dir.mkdir(parents=True,exist_ok=True)
    date=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    dest=args.output_dir/f'IPTH_MES_BOMChange_Source_{date}.zip'
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        z.writestr('README.md','Source-only for BOM Change Review updater. No credentials, .env, DB export or runtime data intentionally collected. REVIEW any hard-coded secrets before sharing.\n')
        z.writestr('manifest.json',json.dumps({'createdUTC':date,'entries':entries},indent=2,ensure_ascii=False))
        for item in entries:
            if item['status']=='FOUND':
                z.write(project/item['path'],'source/'+item['path'])
    print('[COLLECTED]',dest)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
