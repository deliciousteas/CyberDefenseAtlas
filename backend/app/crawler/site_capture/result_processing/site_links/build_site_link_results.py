"""将访问记录和链接关系整理为后续 URL 分类使用的结果。"""
from backend.app.crawler.site_capture.result_processing.url_word_analysis.frequency_count.count_url_words import count_url_words


def build_site_link_results(results, invalid_sites, finish_reason):
    sites = list(results.values())
    urls = {edge['target'] for site in sites for edge in site['edges']}
    return {
        'summary': {
            'input_entries': len(sites),
            'accessible_entries': sum(site['accessible'] for site in sites),
            'discovery_errors': sum(bool(site['error']) for site in sites if site['accessible']),
            'unique_child_urls': len(urls),
            'invalid_entries': len(invalid_sites),
            'finish_reason': finish_reason,
        },
        'sites': sites,
        'invalid_sites': invalid_sites,
        'word_frequency': count_url_words(urls),
    }
