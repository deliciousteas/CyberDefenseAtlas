"""从配置中选择每个主机最短的入口。"""
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit


def normalize_url(url, base=''):
    try:
        parts = urlsplit(urldefrag(urljoin(base, url.strip()))[0])
        if parts.scheme.lower() not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
            return None
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or '/', parts.query, ''))
    except ValueError:
        return None
