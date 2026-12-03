"""将抓取到的 HTML 提取为Markdown。"""
import trafilatura


def extract_webpage_markdown(html, url):
    """使用 Trafilatura 标准模式提取正文，不保留图片和评论。"""
    markdown = trafilatura.extract(html, url=url, output_format='markdown',
                                   include_images=False, include_comments=False,
                                   include_tables=True,include_links=False,with_metadata =True)
    return markdown.strip() if markdown else None
