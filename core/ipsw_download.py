"""从 Apple 官方地址下载 IPSW：断点续传，sha256 核对通过后才改成正式文件名。

没下完的内容留在 <文件名>.part，重跑接着下。地址与 sha256 见 ports/ipsw_sources.py。
"""
import errno
import fcntl
import hashlib
import http.client
import io
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from urllib.parse import urlsplit

from . import gui_ask, log

CHUNK = 1024 * 1024
RETRIES = 5          # 连续这么多次一个字节都没下到才放弃
RETRY_DELAY = 3
_DISK_ERRORS = (errno.ENOSPC, errno.EDQUOT, errno.EIO, errno.EROFS, errno.EFBIG)


def allowed(url):
    """只从 Apple 下载；重定向之后的地址同样要过这一关。"""
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").endswith((".apple.com", ".cdn-apple.com"))


def _check(url):
    if not allowed(url):
        log.die(f"is not Apple download URL, refusing to download: {url}")


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "host"))
    try:
        from fetch_checkra1n import ssl_context
    finally:
        sys.path.pop(0)
    return urllib.request.build_opener(_Redirect, urllib.request.HTTPSHandler(context=ssl_context()))


def confirmed(name, size):
    """下载前先问（网页界面弹窗）；没处可问时（脚本）要设 REFRACT_DOWNLOAD_IPSW=1 才下。"""
    if os.environ.get("REFRACT_DOWNLOAD_IPSW") == "1":
        return True
    answer = gui_ask.ask("ipsw", name, f"{size / 1e9:.1f} GB")
    if answer is not None:
        return answer
    if not sys.stdin.isatty():
        return False
    return input(f"missing {name}, from Apple download ({size / 1e9:.1f} GB)? [y/N] ").strip().lower() in ("y", "yes")


def fetch(dest, url, sha256, size):
    """把 url 下载到 dest。dest 已存在时不动它；失败时 log.die，dest 不会出现。"""
    _check(url)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    with open(part, "ab") as out:
        if hasattr(os, "geteuid") and os.geteuid() == 0 and os.environ.get("SUDO_UID"):
            # ipsw/ 可能链接到仓库外，refract.py 退出时归还属主管不到那里
            os.fchown(out.fileno(), int(os.environ["SUDO_UID"]), int(os.environ.get("SUDO_GID", -1)))
        fcntl.flock(out, fcntl.LOCK_EX)       # 两个进程同时要同一个文件：后来的等前一个下完
        if os.path.exists(dest):
            _drop_if_ours(part, out)
            return
        if _length(out) > size:
            out.truncate(0)
        need = size - _length(out)
        free = shutil.disk_usage(os.path.dirname(dest)).free
        if free < need:
            log.die(f"download {os.path.basename(dest)} also needs {need / 1e9:.1f} GB, "
                    f"{os.path.dirname(dest)} only has {free / 1e9:.1f} GB")
        if need:
            log.log(f"from Apple download {os.path.basename(dest)} ({size / 1e9:.1f} GB, already have {_length(out) / 1e9:.1f} GB)…")
            _download(out, url, size, os.path.basename(dest))
        out.flush()
        os.fsync(out.fileno())
        log.log(f"verify {os.path.basename(dest)} sha256…")
        if _digest(part) != sha256:
            out.truncate(0)                   # 续传接不上好数据，下次从头来
            log.die(f"{os.path.basename(dest)} sha256 does not match the official one, the download was discarded, please re-run")
        os.replace(part, dest)


class _Remote(io.RawIOBase):
    """只读的远程文件，用到哪段取哪段：给 zipfile 看目录、取单个文件。"""

    def __init__(self, url, size):
        self.url, self.size, self.at, self.opener = url, size, 0, _opener()

    def readable(self):
        return True

    seekable = readable

    def tell(self):
        return self.at

    def seek(self, offset, whence=os.SEEK_SET):
        self.at = offset + {os.SEEK_SET: 0, os.SEEK_CUR: self.at, os.SEEK_END: self.size}[whence]
        return self.at

    def readinto(self, buffer):
        want = min(len(buffer), self.size - self.at)
        if want <= 0:
            return 0
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={self.at}-{self.at + want - 1}"})
        for left in reversed(range(RETRIES)):
            try:
                with self.opener.open(request, timeout=60) as response:
                    if response.status != 206:
                        raise OSError("the server does not support ranged requests")
                    data = response.read(want)
                break
            except (OSError, http.client.HTTPException) as exc:
                if not left:
                    log.die(f"from {os.path.basename(self.url)} failed to fetch the file: {exc}")
                time.sleep(RETRY_DELAY)
        buffer[:len(data)] = data
        self.at += len(data)
        return len(data)


def open_remote(url, size):
    """不下整包，直接打开 Apple 的 IPSW：读哪个文件就只取那一段（内容由 HTTPS 和 zip 的 CRC 保证）。"""
    _check(url)
    return zipfile.ZipFile(io.BufferedReader(_Remote(url, size), 4 * CHUNK))


def _length(out):
    return os.fstat(out.fileno()).st_size


def _drop_if_ours(part, out):
    """等锁期间别人已经下完：删掉自己刚建的空 .part（对方改名后，这里的 out 可能就是正式文件，不能动）。"""
    try:
        if os.path.samestat(os.stat(part), os.fstat(out.fileno())) and not _length(out):
            os.unlink(part)
    except FileNotFoundError:
        pass


def _digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(8 * CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(out, url, size, label):
    opener, failures = _opener(), 0
    while _length(out) < size:
        start = _length(out)
        try:
            _transfer(opener, out, url, size, label)
            error = "the connection dropped early"
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 416:               # 服务器不认这个续传位置
                out.truncate(0)
            elif exc.code < 500 and exc.code != 429:
                log.die(f"download {label} failed: HTTP {exc.code}")
            error = f"HTTP {exc.code}"
        except (OSError, http.client.HTTPException) as exc:
            if isinstance(exc, OSError) and exc.errno in _DISK_ERRORS:
                raise
            error = exc
        if _length(out) >= size:
            return
        failures = 0 if _length(out) > start else failures + 1
        if failures >= RETRIES:
            log.die(f"download {label} failed: {error}. the downloaded part is kept, re-running continues the download")
        log.warn(f"download interrupted ({error}), {RETRY_DELAY} s later, resume the download…")
        time.sleep(RETRY_DELAY)


def _transfer(opener, out, url, size, label):
    start = _length(out)
    request = urllib.request.Request(url, headers={"Range": f"bytes={start}-"} if start else {})
    with opener.open(request, timeout=60) as response:
        if start and response.status != 206:
            out.truncate(0)                   # 不支持续传，发来的是整个文件
            start = 0
        elif start and not (response.headers.get("Content-Range") or "").startswith(f"bytes {start}-"):
            raise http.client.HTTPException("the resume position is wrong")
        done = start
        try:
            while chunk := response.read(CHUNK):
                done += len(chunk)
                if done > size:
                    out.truncate(0)
                    log.die(f"{label} is larger than the official file, the download was discarded")
                out.write(chunk)
                log.progress(f"download {label}", done, size)
        finally:
            out.flush()                       # 中断时已收到的也要落进 .part，续传按文件长度算
