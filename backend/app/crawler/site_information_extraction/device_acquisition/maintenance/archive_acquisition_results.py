"""整体归档旧采集批次，逐文件校验内容，不转换旧记录。"""
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re

from backend.app.shared.json_storage import write_json
from backend.app.shared.project_paths import repository_path


def archive_acquisition_results(results_root, archive_id=None):
    root = Path(results_root).resolve()
    batches = sorted((path for path in root.iterdir() if path.is_dir() and path.name != 'archive'),key=lambda path:path.name) if root.exists() else []
    if not batches:
        return None
    archive_id = archive_id or datetime.now().strftime('%Y%m%d_%H%M%S')
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',archive_id):
        raise ValueError('Archive ID must be a simple directory name')
    destination = root/'archive'/archive_id
    if destination.exists():
        raise FileExistsError(destination)
    hashes = {path.relative_to(root).as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for batch in batches for path in batch.rglob('*') if path.is_file()}
    destination.mkdir(parents=True)
    moved = []
    try:
        for batch in batches:
            target = destination/batch.name
            if not batch.resolve().is_relative_to(root) or not target.resolve().is_relative_to(root):
                raise ValueError('Archive path leaves results directory')
            batch.rename(target)
            moved.append((batch,target))
        for relative, digest in hashes.items():
            if hashlib.sha256((destination/relative).read_bytes()).hexdigest() != digest:
                raise ValueError(f'Archive verification failed: {relative}')
        write_json(destination/'archive_manifest.json',{'archived_at':datetime.now(timezone.utc).isoformat(),'original_root':str(root),'verified_files':len(hashes),'sha256':hashes})
    except Exception:
        for original, target in reversed(moved):
            if target.exists() and not original.exists():
                target.rename(original)
        raise
    return destination


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results-root',required=True)
    parser.add_argument('--archive-id')
    args=parser.parse_args()
    destination=archive_acquisition_results(repository_path(args.results_root),args.archive_id)
    print(destination or 'No active batches to archive')


if __name__ == '__main__':
    main()
