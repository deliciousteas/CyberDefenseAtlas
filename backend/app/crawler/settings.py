"""Scrapy project settings; CLI entrypoints retain their explicit crawl limits."""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from pathlib import Path
import sys
BOT_NAME = 'crawler'
SPIDER_MODULES = ['backend.app.crawler.site_capture.site_input.check_site_accessibility', 'backend.app.crawler.site_capture.link_capture.crawl_site_links', 'backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.crawl_device_pages']
NEWSPIDER_MODULE = 'backend.app.crawler'
ROBOTSTXT_OBEY = True
CONCURRENT_REQUESTS_PER_DOMAIN = 1
DOWNLOAD_DELAY = 3
RANDOMIZE_DOWNLOAD_DELAY = True
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 2
AUTOTHROTTLE_MAX_DELAY = 30
AUTOTHROTTLE_TARGET_CONCURRENCY = 8.0
DEPTH_PRIORITY = 1
SCHEDULER_DISK_QUEUE = 'scrapy.squeues.PickleFifoDiskQueue'
SCHEDULER_MEMORY_QUEUE = 'scrapy.squeues.FifoMemoryQueue'
MAX_PAGES_PER_SITE = 25
DUPEFILTER_CLASS = 'scrapy.dupefilters.RFPDupeFilter'
COOKIES_ENABLED = True
DOWNLOAD_TIMEOUT = 30
RETRY_ENABLED = True
RETRY_TIMES = 3
RETRY_HTTP_CODES = [403, 408, 429, 500, 502, 503, 504, 522, 524]
TELNETCONSOLE_ENABLED = False
REMOTE_CONTROL_ENABLED = False
FEED_EXPORT_ENCODING = 'utf-8'
