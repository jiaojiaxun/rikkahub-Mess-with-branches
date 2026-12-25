"""Disk cache and retry wrapper for the patch scripts that download upstream files.

Nine scripts in `scripts/` fetch things from the internet while the CI build is
running: upstream Kotlin and Java sources (batch34, 355b, 357), prebuilt `.so`
binaries (batch219, 220), a busybox zip (306), and the mirror comparison in
batch133. Every clean run paid for those downloads again, and every one of them is
a way for somebody else's outage to turn our build red.

This module is imported automatically by Python at startup whenever its folder
is on `PYTHONPATH` (`sitecustomize` is a documented hook, not a hack). It
replaces `urllib.request.urlopen` and `urllib.request.urlretrieve` with cached,
retrying versions:

* a URL that has been fetched before is served from disk, no network at all;
* a URL that has not is fetched with up to four attempts, backing off on 408, 429,
  5xx and connection errors (run 774 died because one such request was skipped
  and a Java file never landed);
* anything else - a 404, say - still fails on the first attempt, because retrying
  a permanent error only makes the diagnosis slower;
* failures are never cached, so an outage is retried next time rather than being
  remembered as an answer.

The cache is opt-in. With `RIKKAHUB_NET_CACHE` unset this module returns
immediately and nothing in the interpreter changes, which is what the local
scripts and the `Verify` steps run with. CI sets it to a directory that
`actions/cache` persists between runs.

Cached and uncached builds produce byte-identical trees; the only thing that
changes is where the bytes came from. That was verified by diffing the full
source tree of a cached run against an uncached one.
"""

import hashlib
import io
import os
import sys
import time
import urllib.error
import urllib.request

_ENV = 'RIKKAHUB_NET_CACHE'
_RETRY_ENV = 'RIKKAHUB_NET_RETRY'
_state = {'hit': 0, 'miss': 0, 'err': 0, 'retry': 0}

# Temporary failures we retry instead of giving up on: a runner sharing an IP
# with every other job in the account gets 429s from raw.githubusercontent.com,
# and one skipped file is enough to break the Java compile later.
_RETRY_STATUS = (408, 429, 500, 502, 503, 504)


def _attempts():
    try:
        return max(1, min(8, int(os.environ.get(_RETRY_ENV, '4'))))
    except ValueError:
        return 4


def _retry(call, url):
    attempts = _attempts()
    for attempt in range(attempts):
        try:
            return call()
        except urllib.error.HTTPError as exc:
            if exc.code not in _RETRY_STATUS or attempt == attempts - 1:
                raise
            delay = 2 ** attempt
            retry_after = exc.headers.get('Retry-After') if exc.headers else None
            try:
                delay = max(delay, int(retry_after))
            except (TypeError, ValueError):
                pass
            _state['retry'] += 1
            sys.stderr.write('netcache: %s -> HTTP %d, retrying in %ds (%d/%d)\n'
                             % (url, exc.code, delay, attempt + 1, attempts))
            time.sleep(delay)
        except Exception as exc:
            if attempt == attempts - 1:
                sys.stderr.write('netcache: %s failed after %d attempts: %s\n'
                                 % (url, attempts, exc))
                raise
            delay = 2 ** attempt
            _state['retry'] += 1
            sys.stderr.write('netcache: %s -> %s, retrying in %ds (%d/%d)\n'
                             % (url, exc, delay, attempt + 1, attempts))
            time.sleep(delay)
    raise RuntimeError('retry loop fell through for %s' % url)


def _cache_root():
    raw = os.environ.get(_ENV)
    if not raw:
        return None
    path = os.path.abspath(raw)
    try:
        if not os.path.isdir(path):
            os.makedirs(path)
    except OSError:
        return None
    return path


def _path_for(root, url):
    name = hashlib.sha256(url.encode('utf-8', 'replace')).hexdigest()
    return os.path.join(root, name + '.bin')


def _store(path, data):
    tmp = path + '.tmp%d' % os.getpid()
    try:
        with open(tmp, 'wb') as handle:
            handle.write(data)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


class _CachedResponse(object):
    """The small part of `http.client.HTTPResponse` the scripts actually use."""

    status = 200
    reason = 'OK (cached)'

    def __init__(self, url, data):
        self._buffer = io.BytesIO(data)
        self._url = url
        self.headers = {}
        self.msg = 'cached'

    def read(self, amount=None):
        return self._buffer.read() if amount is None else self._buffer.read(amount)

    def geturl(self):
        return self._url

    def getcode(self):
        return 200

    def info(self):
        return self.headers

    def close(self):
        self._buffer.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _url_of(target):
    if isinstance(target, urllib.request.Request):
        return target.full_url
    if isinstance(target, str):
        return target
    return None


def _install():
    real_urlopen = urllib.request.urlopen
    real_urlretrieve = urllib.request.urlretrieve
    root = _cache_root()

    def urlopen(url, data=None, timeout=None, **kwargs):
        target = _url_of(url)
        # POSTs and non-http schemes (file:, data:) are passed straight through.
        if target is None or data is not None or not target.lower().startswith(('http://', 'https://')):
            return real_urlopen(url, data=data, timeout=timeout, **kwargs)
        path = _path_for(root, target)
        if os.path.exists(path):
            try:
                with open(path, 'rb') as handle:
                    cached = handle.read()
                if cached:
                    _state['hit'] += 1
                    return _CachedResponse(target, cached)
            except OSError:
                pass

        def _fetch():
            response = real_urlopen(url, data=data, timeout=timeout, **kwargs)
            try:
                return response.read()
            finally:
                try:
                    response.close()
                except Exception:
                    pass

        try:
            payload = _retry(_fetch, target)
        except Exception:
            _state['err'] += 1
            raise
        if payload:
            _state['miss'] += 1
            _store(path, payload)
        return _CachedResponse(target, payload)

    def urlretrieve(url, filename=None, reporthook=None, data=None):
        target = _url_of(url)
        if target is None or data is not None or not target.lower().startswith(('http://', 'https://')):
            return real_urlretrieve(url, filename, reporthook, data)
        path = _path_for(root, target)
        payload = None
        if os.path.exists(path):
            try:
                with open(path, 'rb') as handle:
                    payload = handle.read()
            except OSError:
                payload = None
        if payload:
            _state['hit'] += 1
        else:
            def _fetch():
                temp_name, _headers = real_urlretrieve(url, None, reporthook, data)
                try:
                    with open(temp_name, 'rb') as handle:
                        return handle.read()
                finally:
                    try:
                        os.remove(temp_name)
                    except OSError:
                        pass

            try:
                payload = _retry(_fetch, target)
            except Exception:
                _state['err'] += 1
                raise
            _state['miss'] += 1
            if payload:
                _store(path, payload)
        if filename:
            with open(filename, 'wb') as handle:
                handle.write(payload)
        return (filename, {})

    urllib.request.urlopen = urlopen
    urllib.request.urlretrieve = urlretrieve

    def _report():
        if _state['hit'] or _state['miss'] or _state['err'] or _state['retry']:
            sys.stderr.write('netcache: %d hit, %d miss, %d retry, %d error\n'
                             % (_state['hit'], _state['miss'], _state['retry'], _state['err']))

    import atexit
    atexit.register(_report)


if _cache_root() is not None:
    try:
        _install()
    except Exception:
        # A broken cache must never break a build; fall back to plain urllib.
        pass
