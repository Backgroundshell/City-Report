"""Bounded credential-free public HTTPS readiness checks for deployment."""
import argparse
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit


def origin(value):
    try:
        parts=urlsplit(value)
        valid=parts.scheme=='https' and parts.hostname and not parts.username and not parts.password and not parts.query and not parts.fragment and parts.path in ('','/')
        parts.port
    except ValueError:valid=False
    if not valid:raise ValueError('Configure CITYREPORT_PUBLIC_URL as a trusted HTTPS origin.')
    return value.rstrip('/')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def check_public(value,*,attempts=4,opener=None,pause=time.sleep):
    base=origin(value)
    client=opener or urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    for attempt in range(attempts):
        try:
            for path,expected in (('/login',200),('/api/ready',200),('/api/session',401)):
                request=urllib.request.Request(base+path,headers={'Accept':'application/json' if path.startswith('/api/') else 'text/html','Cache-Control':'no-cache'})
                try:response=client.open(request,timeout=5)
                except urllib.error.HTTPError as error:response=error
                with response:
                    body=response.read(32769)
                    if response.code!=expected or len(body)>32768:raise ValueError('Unexpected public response.')
                    if path=='/login' and b'login-form' not in body:raise ValueError('Login page missing.')
                    if path=='/api/ready' and json.loads(body)!={'status':'ready'}:raise ValueError('Backend unavailable.')
                    if path=='/api/session' and json.loads(body)!={'user':None}:raise ValueError('Unexpected anonymous session.')
            return True
        except (OSError,ValueError,urllib.error.URLError):
            if attempt+1<attempts:pause(2)
    return False


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('public-health','validate-url'))
    args=parser.parse_args(argv)
    try:
        url=origin(os.getenv('CITYREPORT_PUBLIC_URL',''))
        if args.command=='validate-url':return 0
        if check_public(url):return 0
    except ValueError:
        print('Trusted public HTTPS origin is missing or invalid.');return 2
    print('Public application readiness failed; inspect TLS, proxy and backend availability.')
    return 1


if __name__=='__main__':raise SystemExit(main())
