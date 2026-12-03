"""Resume CVE enrichment for an existing acquisition batch."""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse

from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher, enrich_saved_batch
from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records import CveSearcher
from backend.app.shared.project_paths import repository_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, help='devices.json 设备数组；兼容历史 v2 JSON')
    parser.add_argument('--refresh-cves', action='store_true', help='Ignore successful device states and refresh API response cache')
    args = parser.parse_args()
    path = repository_path(args.input)
    if not path.is_file():
        parser.error(f'Input batch not found: {path}')
    searcher = CveSearcher(path.parent/'cve_cache', refresh=args.refresh_cves)
    enrich_saved_batch(path, AcquisitionCveEnricher(searcher, refresh=args.refresh_cves))


if __name__ == '__main__':
    main()
