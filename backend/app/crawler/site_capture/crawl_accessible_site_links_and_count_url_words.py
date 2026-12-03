"""兼容脚本名；采集流程由 run_pipeline 统一组织。"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from pathlib import Path
import sys


from backend.app.crawler.site_capture.run_pipeline import main

if __name__ == "__main__":
    main()
