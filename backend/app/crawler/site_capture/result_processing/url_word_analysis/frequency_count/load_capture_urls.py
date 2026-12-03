"""Read edge targets, never trust the historical word_frequency table."""
import json
from urllib.parse import urlsplit

def load_capture_urls(path):
    result=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(result.get('sites'),list):raise ValueError('Input must contain sites')
    urls=set();invalid=0;edges=0
    for site in result['sites']:
        if not isinstance(site,dict) or not isinstance(site.get('edges'),list):raise ValueError('Each site must contain edges')
        for edge in site['edges']:
            edges+=1
            url=edge.get('target') if isinstance(edge,dict) else edge
            try:
                parts=urlsplit(url) if isinstance(url,str) else None
                if not parts or parts.scheme.casefold() not in ('http','https') or not parts.hostname:
                    invalid+=1;continue
            except ValueError:
                invalid+=1;continue
            urls.add(url)
    return urls,{'site_count':len(result['sites']),'input_edges':edges,'invalid_edge_targets':invalid,'historical_summary':result.get('summary',{})}
