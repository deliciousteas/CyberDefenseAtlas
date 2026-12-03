from urllib.parse import unquote, urljoin, urlsplit

NON_HTML_SUFFIXES = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.ico', '.bmp',
                     '.mp4', '.mov', '.webm', '.avi', '.m4v', '.mp3', '.wav', '.pdf', '.zip',
                     '.doc', '.docx', '.docm', '.dot', '.dotx', '.rtf', '.xls', '.xlsx', '.xlsm',
                     '.xlsb', '.xlt', '.xltx', '.ppt', '.pptx', '.pptm', '.csv', '.odt', '.ods')


def is_non_html_url(url):
    """判断地址是否指向非网页文件。"""
    return unquote(urlsplit(url).path).lower().endswith(NON_HTML_SUFFIXES)


class NonHtmlRedirectBoundaryMiddleware:
    """阻止网页请求重定向到已知的非网页文件。"""
    def process_response(self, request, response):
        if response.status in (301, 302, 303, 307, 308) and response.headers.get('Location'):
            target = urljoin(response.url, response.headers['Location'].decode('latin-1'))
            if is_non_html_url(target):
                request.meta['dont_redirect'] = True
        return response
