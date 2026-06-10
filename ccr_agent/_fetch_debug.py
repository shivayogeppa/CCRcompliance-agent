import asyncio
from ccr_agent.crawl_client import CrawlClient, CrawlSettings


async def main():
    settings = CrawlSettings()
    async with CrawlClient(settings) as c:
        try:
            res = await c.crawl('https://govt.westlaw.com/calregs')
        except Exception as e:
            print('CRAWL_ERROR', e)
            return
        html = getattr(res, 'html', '') or ''
        print('HAS_HTML', bool(html))
        print('HTML_LEN', len(html))
        print(html[:3000])


if __name__ == '__main__':
    asyncio.run(main())
