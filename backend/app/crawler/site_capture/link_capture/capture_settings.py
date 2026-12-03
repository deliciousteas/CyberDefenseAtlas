"""两个采集阶段共用的 robots、边界、限速和重试配置。"""
CAPTURE_SETTINGS = {
    'BOT_NAME': 'hierarchy_capture',
    'USER_AGENT': 'KnowledgeBaseHierarchyBot/1.0',
    'ROBOTSTXT_OBEY': True,
    'CONCURRENT_REQUESTS': 16,
    'CONCURRENT_REQUESTS_PER_DOMAIN': 1,
    # 避免 Windows select 句柄耗尽。
    'CONCURRENT_CONNECTIONS_PER_HANDLER': 32,
    'CONNECTION_KEEPALIVE_TIMEOUT': 15,
    'DOWNLOAD_DELAY': 2,
    'DOWNLOAD_TIMEOUT': 12,
    'DOWNLOAD_MAXSIZE': 2 * 1024 * 1024,
    'RETRY_TIMES': 2,
    'RETRY_HTTP_CODES': [408, 500, 502, 503, 504],
    'HTTPERROR_ALLOW_ALL': True,
    'TELNETCONSOLE_ENABLED': False,
    'MEMUSAGE_ENABLED': False,
    'LOG_LEVEL': 'WARNING',
    'DOWNLOADER_MIDDLEWARES': {
        'scrapy.downloadermiddlewares.robotstxt.RobotsTxtMiddleware': None,
        'backend.app.crawler.shared.web_access.crawl_policy.ConservativeRobotsMiddleware': 100,
        'backend.app.crawler.shared.web_access.crawl_policy.RedirectBoundaryMiddleware': 610,
    },
}
