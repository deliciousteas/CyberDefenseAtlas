"""读取候选页面，抓取正文并使用智能体提取网络防御产品。"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import argparse
from datetime import datetime, timezone
import hashlib
import json
import sys
from pathlib import Path
from scrapy.crawler import CrawlerProcess

from backend.app.shared.project_paths import REPOSITORY_ROOT
HERE = Path(__file__).resolve().parent
from backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.crawl_device_pages import DevicePageSpider
from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.extract_device_products import ProductExtractorAgent
from backend.app.crawler.site_information_extraction.device_acquisition.candidate_input.load_product_site_links import load_product_site_links
from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.model_connection.create_device_page_model import create_device_page_model
from backend.app.crawler.site_information_extraction.device_acquisition.candidate_input.sample_candidate_urls import sample_candidate_urls
from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_extraction_prompt import build_product_extractor_prompt
from backend.app.shared.json_storage import write_json
from backend.app.shared.project_rules import load_project_rules
from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.polish_device_specs import POLISH_PROMPT

DEFAULT_INPUT = HERE.parent / 'url_classification' / 'results' / 'selected_product_url_pages.json'
DEFAULT_OUTPUT = HERE / 'results' / ('acquisition_'+datetime.now().strftime('%Y%m%d_%H%M%S'))


def main():
    """读取运行参数，启动候选页面抓取。
        检查有设备页面的edges_length，最大值为289，故max-pages为300
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--resume', action='store_true', help='在原批次目录接续采集')
    parser.add_argument('--resume-preview', action='store_true', help='离线盘点原批次，不启动采集')
    parser.add_argument('--prepare-resume', action='store_true', help='离线快照并准备原批次，不启动采集')
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--max-sites', type=int, default=0, help='最多处理的网站数；0 表示全部')
    parser.add_argument('--max-pages', type=int, default=0, help='每站最多处理的候选页面；0 表示不限')
    parser.add_argument('--model-concurrency', type=int, default=1000, help='模型调用并发上限，默认 1000；与网页请求并发独立')
    parser.add_argument('--sample-sites',type=int,default=0,help='跨网站随机抽样数量，0 表示不抽样')
    parser.add_argument('--sample-pages',type=int,default=5,help='抽样时每个网站选择的 URL 数')
    parser.add_argument('--seed',type=int,default=42,help='抽样随机种子')
    parser.add_argument('--model', default=None, help='覆盖项目模型名称')
    parser.add_argument('--skip-cves', action='store_true', help='只采集基本属性，不查询 CVE')
    args = parser.parse_args()
    args.input = REPOSITORY_ROOT/args.input
    args.output_dir = REPOSITORY_ROOT/args.output_dir
    if args.resume_preview or args.prepare_resume:
        from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.resume_inventory import inspect_resume_batch, prepare_resume_batch
        inventory=(prepare_resume_batch if args.prepare_resume else inspect_resume_batch)(args.output_dir)
        print(json.dumps({key:inventory[key] for key in ('devices','action_counts','cve_complete','cve_pending_ids')},ensure_ascii=False,indent=2))
        return
    if args.max_sites < 0 or args.max_pages < 0:
        parser.error('max-sites 和 max-pages 不得为负')
    if args.model_concurrency < 1:
        parser.error('model-concurrency 必须大于 0')
    if args.sample_sites < 0 or args.sample_pages < 1:
        parser.error('抽样网站数必须非负，页面数必须为正')
    if args.sample_sites and (args.max_sites or (args.max_pages and args.max_pages < args.sample_pages)):
        parser.error('抽样模式不要设置 max-sites，max-pages 不能截断抽样清单')
    if args.output_dir.resolve() == args.input.resolve() or args.input.resolve().is_relative_to(args.output_dir.resolve()):
        parser.error('输入 JSON 不能位于输出目录内')
    if args.output_dir.exists() and any(args.output_dir.iterdir()) and not args.resume:
        parser.error('输出目录非空，请指定新目录')
    sites = load_product_site_links(args.input, args.max_sites)
    if args.resume:
        selection=json.loads((args.output_dir/'sample_urls.json').read_text(encoding='utf-8-sig'))
        if selection.get('source_sha256') != hashlib.sha256(args.input.read_bytes()).hexdigest():
            parser.error('接续输入文件摘要与原批次不一致')
        sites=selection['sites']
    if args.sample_sites:
        sites=sample_candidate_urls(sites,args.sample_sites,args.sample_pages,args.seed)
    extractor = ProductExtractorAgent(create_device_page_model(args.model))
    args.output_dir.mkdir(parents=True,exist_ok=True)
    prompt=build_product_extractor_prompt()
    _rules,rule_hashes=load_project_rules()
    if args.resume:
        manifest=json.loads((args.output_dir/'manifest.json').read_text(encoding='utf-8-sig'))
        signatures={'rules_sha256':rule_hashes,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                    'polish_prompt_sha256':hashlib.sha256(POLISH_PROMPT.encode()).hexdigest()}
        for key,value in signatures.items():
            if key in manifest and manifest[key] != value:
                parser.error('接续规则或提示词摘要不一致: '+key)
    if not args.resume:
        selection={'source':str(args.input),'source_sha256':hashlib.sha256(args.input.read_bytes()).hexdigest(),
                   'seed':args.seed if args.sample_sites else None,'sample_sites':args.sample_sites,
                   'sample_pages':args.sample_pages if args.sample_sites else None,'sites':sites}
        original=json.loads(args.input.read_text(encoding='utf-8-sig'))
        if not args.sample_sites and isinstance(original,dict) and original.get('sample_sites'):
            selection['replay_of']={key:original.get(key) for key in ('source','source_sha256','seed','sample_sites','sample_pages')}
        write_json(args.output_dir/'sample_urls.json',selection)
        write_json(args.output_dir/'manifest.json',{'schema_version':'device_acquisition_v4','created_at':datetime.now(timezone.utc).isoformat(),
                   'input_sha256':selection['source_sha256'],'rules_sha256':rule_hashes,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                   'polish_prompt_sha256':hashlib.sha256(POLISH_PROMPT.encode()).hexdigest(),
                   'model_concurrency':args.model_concurrency,'skip_cves':args.skip_cves,'fresh_extraction':True,'human_review':'pending',
                   'full_run_authorized':False,'sampling':{key:selection[key] for key in ('seed','sample_sites','sample_pages')}})
        (args.output_dir/'prompt_snapshot.txt').write_text(prompt,encoding='utf-8')
        (args.output_dir/'polish_prompt_snapshot.txt').write_text(POLISH_PROMPT,encoding='utf-8')
    settings = {'USER_AGENT': 'KnowledgeBaseHierarchyBot/1.0', 'ROBOTSTXT_OBEY': True,
                'CONCURRENT_REQUESTS': 32, 'CONCURRENT_REQUESTS_PER_DOMAIN': 1,
                'CONCURRENT_CONNECTIONS_PER_HANDLER': 32, 'CONNECTION_KEEPALIVE_TIMEOUT': 15,
                'DOWNLOAD_DELAY': 2, 'DOWNLOAD_TIMEOUT': 12, 'DOWNLOAD_MAXSIZE': 2 * 1024 * 1024,
                'RETRY_TIMES': 2, 'RETRY_HTTP_CODES': [408, 500, 502, 503, 504],
                'HTTPERROR_ALLOW_ALL': True, 'TELNETCONSOLE_ENABLED': False, 'REMOTE_CONTROL_ENABLED': False, 'MEMUSAGE_ENABLED': False,
                'LOG_LEVEL': 'WARNING','HTTPCACHE_ENABLED':False,
                'LOG_FILE':str(args.output_dir/'run.log'),'LOG_ENCODING':'utf-8',
                'DOWNLOADER_MIDDLEWARES': {'scrapy.downloadermiddlewares.robotstxt.RobotsTxtMiddleware': None,
                    'backend.app.crawler.shared.web_access.crawl_policy.ConservativeRobotsMiddleware': 100, 'backend.app.crawler.shared.web_access.crawl_policy.RedirectBoundaryMiddleware': 610,
                    'backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.filter_non_html_redirects.NonHtmlRedirectBoundaryMiddleware': 611}}
    process = CrawlerProcess(settings)
    print(f'候选文件: {args.input}', flush=True)
    print(f'待处理网站: {len(sites)}；每站页面上限: {args.max_pages or "无限制"}', flush=True)
    for site in sites:
        print(f"网站: {site.get('name', '')} | {site['entry']} | 候选链接: {len(site['edges'])}", flush=True)
    print(f'模型调用并发上限: {args.model_concurrency}；网页请求全局上限: 32，每域名: 1', flush=True)
    print('工作流: 读取已筛选的候选链接 → 提取网页正文 → 单智能体提取产品', flush=True)
    print(f'结果目录: {args.output_dir}', flush=True)
    failures=[]
    pending=process.crawl(DevicePageSpider, sites=sites, extractor=extractor, output_dir=args.output_dir,
                  max_pages=args.max_pages, model_concurrency=args.model_concurrency, skip_cves=args.skip_cves, resume=args.resume)
    pending.addErrback(lambda failure:failures.append(failure.type.__name__))
    process.start()
    if failures:
        raise RuntimeError('采集启动或运行失败: '+', '.join(failures))
    report_path=args.output_dir/'processing_report.json'
    if not report_path.is_file():
        raise RuntimeError('未生成采集报告')
    report=json.loads(report_path.read_text(encoding='utf-8'))
    print(json.dumps(report,ensure_ascii=False),flush=True)
    if report['processed_urls'] != report['candidate_urls']:
        raise RuntimeError('存在未完成 URL，请检查批次报告；不自动进入全量')


if __name__ == '__main__':
    main()
