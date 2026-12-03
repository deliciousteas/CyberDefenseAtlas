"""以可追溯文件名保存网页 Markdown 与检索结果。"""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit


def safe_slug(value, fallback):
    """将名称转换为 Windows 可用的短文件名。"""
    value = re.sub(r'[^a-z0-9]+', '_', unquote(value).lower()).strip('_')[:55]
    return value or fallback


def save_page_markdown(output_dir, company, website, url, markdown):
    """按域名、路径与 URL 摘要保存正文，并返回相对路径。"""
    host = urlsplit(website).hostname or 'site'
    company_slug = safe_slug(company, 'company')
    host_slug = safe_slug(host, 'site')
    path_slug = safe_slug(urlsplit(url).path, 'home')
    digest = hashlib.sha256(url.encode('utf-8')).hexdigest()[:12]
    path = output_dir / 'pages' / f'{company_slug}__{host_slug}' / f'{path_slug}__{digest}.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'来源 URL: {url}\n\n{markdown}\n', encoding='utf-8')
    return path.relative_to(output_dir).as_posix()
