"""Recompute URL word frequencies offline and write an immutable result batch."""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
ROOT=REPOSITORY_ROOT
from backend.app.crawler.site_capture.result_processing.site_links.capture_paths import default_capture_input
from backend.app.crawler.site_capture.result_processing.url_word_analysis.frequency_count.load_capture_urls import load_capture_urls as load
from backend.app.crawler.site_capture.result_processing.url_word_analysis.frequency_count.count_url_words import analyze_url_words as analyze
from backend.app.crawler.site_capture.result_processing.url_word_analysis.url_parsing import parse_url_path as parse
from backend.app.crawler.site_capture.result_processing.url_word_analysis.visualization import chart_style as style
from backend.app.crawler.site_capture.result_processing.url_word_analysis.visualization.render_word_cloud import render_word_cloud as cloud
from backend.app.crawler.site_capture.result_processing.url_word_analysis.visualization.render_frequency_bars import render_frequency_bars as bars

HERE = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = default_capture_input()

def write_json(path,payload):path.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=DEFAULT_INPUT)
    parser.add_argument('--output-dir',type=Path,default=None,help='New empty batch directory')
    parser.add_argument('--top',type=int,default=20)
    args=parser.parse_args()
    args.input=ROOT/args.input
    if args.output_dir is not None:
        args.output_dir=ROOT/args.output_dir
    if not 1<=args.top<=20:parser.error('--top must be between 1 and 20')
    urls,input_report=load(args.input)
    rows,filter_report=analyze(urls)
    if not rows:parser.error('No words remain after URL filtering')
    output=args.output_dir or HERE/'results/url_word_analysis'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    if args.input.resolve().is_relative_to(output.resolve()):parser.error('Input must not be inside output')
    if output.exists() and any(output.iterdir()):parser.error('Output directory must be empty')
    style.configure_chart_style();output.mkdir(parents=True,exist_ok=True)
    counts={row['word']:row['occurrences'] for row in rows}
    cloud_report=cloud(counts,output/'url_word_cloud.png',len(urls))
    ranking=bars(counts,output/'url_word_frequency_top.png',len(urls),args.top)
    write_json(output/'word_frequency.json',rows)
    with (output/'word_frequency.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['word','occurrences','url_count']);writer.writeheader();writer.writerows(rows)
    write_json(output/'filter_report.json',{**input_report,**filter_report})
    manifest={'created_at':datetime.now().astimezone().isoformat(),'input':str(args.input.resolve()),'input_sha256':hashlib.sha256(args.input.read_bytes()).hexdigest(),'blacklist_sha256':hashlib.sha256(parse.BLACKLIST_PATH.read_bytes()).hexdigest(),'blacklist':json.loads(parse.BLACKLIST_PATH.read_text(encoding='utf-8')),'count_metric':'occurrences','word_cloud':cloud_report,'bars':{'top':args.top,'color':style.NAVY},'top_words':ranking}
    write_json(output/'manifest.json',manifest)
    print(json.dumps({'output':str(output),'unique_urls':len(urls),'raw_distinct_words':filter_report['raw_distinct_words'],'retained_distinct_words':len(rows),'top_twenty':ranking},ensure_ascii=True))

if __name__=='__main__':main()
