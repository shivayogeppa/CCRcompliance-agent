import urllib.request, re, sys
url='https://govt.westlaw.com/calregs'
req=urllib.request.Request(url, headers={'User-Agent':'CCRComplianceAgent/0.1'})
try:
    with urllib.request.urlopen(req, timeout=20) as resp:
        html=resp.read().decode('utf-8',errors='ignore')
except Exception as e:
    print('FETCH_ERROR', e)
    sys.exit(0)
anchors = re.findall(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, flags=re.I|re.S)
print('ANCHORS_FOUND', len(anchors))
for i,(href,text) in enumerate(anchors[:40]):
    clean_text = re.sub(r'\s+',' ', re.sub('<[^>]+>','', text)).strip()
    print(i+1, href, '|', clean_text[:200])
print('\nHTML_HEAD_SNIPPET:\n', html[:2400])
