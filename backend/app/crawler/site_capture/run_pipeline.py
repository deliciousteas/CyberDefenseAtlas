"""依次检查网站可访问性、采集一层链接并保存结果。"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse
from pathlib import Path
import sys


from scrapy.crawler import CrawlerProcess

from backend.app.crawler.site_capture.link_capture.capture_settings import CAPTURE_SETTINGS
from backend.app.crawler.site_capture.link_capture.crawl_site_links import SiteLinkSpider
from backend.app.crawler.site_capture.result_processing.site_links.save_site_link_results import save_accessible_sites, save_site_link_results
from backend.app.crawler.site_capture.site_input.check_site_accessibility import SiteAccessibilitySpider
from backend.app.crawler.site_capture.site_input.load_site_entries import load_sites

HERE = Path(__file__).resolve().parent
SITES_YAML = REPOSITORY_ROOT/'backend/app/config/sites_reference_config/sites.yaml'
DEFAULT_OUTPUT = HERE/'results/site_links/latest_capture/accessible_site_links_and_url_word_counts.json'


def run_capture(entries, invalid_sites, output_path, accessible_output, settings=None):
    """同一 reactor 中顺序运行两个爬虫；清单保存失败时不启动链接采集。"""
    process = CrawlerProcess(settings if settings is not None else CAPTURE_SETTINGS)
    results = {}
    failures = []
    accessibility = process.create_crawler(SiteAccessibilitySpider)

    def capture_links(_result):
        if accessibility.stats.get_value('finish_reason') != 'finished':
            raise RuntimeError('可访问性检查未正常完成，停止链接采集')
        checked = accessibility.spider
        save_accessible_sites(checked.accessible_sites, accessible_output)
        print(f'可访问网址数量: {len(checked.accessible_sites)}/{len(entries)}；已保存至 {accessible_output}', flush=True)
        if not checked.accessible_sites:
            save_site_link_results(results, 'finished', invalid_sites, output_path)
            return None
        capture = process.create_crawler(SiteLinkSpider)
        pending = process.crawl(capture, entries=checked.accessible_sites, results=results, blocked_hosts=checked.blocked_hosts)
        pending.addCallback(lambda _: save_site_link_results(results, capture.stats.get_value('finish_reason'), invalid_sites, output_path))
        return pending

    pending = process.crawl(accessibility, entries=entries, results=results)
    pending.addCallback(capture_links)
    pending.addErrback(lambda failure: failures.append(failure))
    process.start()
    if failures:
        failures[0].raiseException()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sites', type=int, default=None, help='最多处理多少个不同的有效入口，默认全部')
    parser.add_argument('--input', type=Path, default=SITES_YAML, help='输入网站 YAML')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='输出 JSON 文件')
    parser.add_argument('--accessible-output', type=Path, default=None, help='可访问网址输出 YAML，默认与 JSON 同目录')
    args = parser.parse_args()
    args.input = REPOSITORY_ROOT/args.input
    args.output = REPOSITORY_ROOT/args.output
    args.accessible_output = REPOSITORY_ROOT/args.accessible_output if args.accessible_output is not None else args.output.parent/'accessible_sites.yaml'
    if args.sites is not None and args.sites < 1:
        parser.error('--sites 必须是正整数')
    if args.output.resolve() == args.input.resolve():
        parser.error('输出文件不能与输入 YAML 相同')
    if args.accessible_output.resolve() in (args.input.resolve(), args.output.resolve()):
        parser.error('可访问网址输出不能与输入 YAML 或结果 JSON 相同')
    for target in (args.output, args.accessible_output):
        if target.exists():
            parser.error(f'输出目标已存在，不覆盖已有结果，请指定新批次路径: {target}')
    entries, invalid = load_sites(args.input, args.sites)
    if not entries:
        parser.error('输入文件中没有有效网站入口')
    print(f'有效入口: {len(entries)}；无效入口: {len(invalid)}', flush=True)
    run_capture(entries, invalid, args.output, args.accessible_output)


if __name__ == '__main__':
    main()
