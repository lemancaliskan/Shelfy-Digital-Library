"""Bounded cover I/O. Network requests are explicit, HTTPS and public-address only."""
import http.client
import ipaddress
import os
import re
import socket
import ssl
import stat
import struct
import time
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote

MAX_COVER_BYTES = 12 * 1024**2
MAX_LEGACY_COVER_BYTES = 32 * 1024**2
MAX_PIXELS = 30_000_000
MAX_DIMENSION = 16384
MAX_REDIRECTS = 4
NETWORK_TIMEOUT = 30


def is_remote_source(value):
    return bool(re.match(r'^https?://', str(value), re.I))


def local_cover_path(value):
    """Reject network/device paths before performing a filesystem operation."""
    raw = os.fspath(value)
    normalized = raw.replace('\\', '/')
    if (not raw or any(ord(c) < 32 for c in raw) or normalized.startswith('//') or
            ':' in normalized[2 if re.match(r'^[A-Za-z]:/', normalized) else 0:]):
        raise ValueError('Choose a local image file, not a network or device path.')
    path = Path(raw).absolute()
    if os.name == 'nt':
        import ctypes
        # Reject mapped network drives as well as explicit UNC paths.
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) not in (2, 3, 5, 6):
            raise ValueError('Choose an image on a local drive.')
    # Do not traverse symlinks or Windows reparse points in cover paths.
    for part in reversed((path, *path.parents)):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Linked cover paths are not supported.')
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('Choose a regular image file.')
    return path


def image_format(header):
    """Identify a small raster allowlist *before* invoking any Qt decoder."""
    if header.startswith(b'\x89PNG\r\n\x1a\n'):
        return b'png'
    if header.startswith(b'\xff\xd8\xff'):
        return b'jpeg'
    if header.startswith(b'BM'):
        return b'bmp'
    if header[:4] == b'RIFF' and header[8:12] == b'WEBP':
        return b'webp'
    raise ValueError('Unsupported cover format. Use PNG, JPEG, BMP or WebP.')


def bounded_copy(incoming, output, limit=MAX_COVER_BYTES):
    total = 0
    while True:
        chunk = incoming.read(min(65536, limit - total + 1))
        if not chunk:
            return total
        total += len(chunk)
        if total > limit:
            raise ValueError('Cover exceeds the size limit.')
        output.write(chunk)


def validate_raster(path, *, limit=MAX_COVER_BYTES, target_size=None):
    """Return format and decoded QImage, or format only in a headless data test.

    Production GUI imports always have Qt. Headless mode never decodes an image;
    it checks only file size and signature. The display path repeats the checks.
    """
    path = local_cover_path(path)
    if not 0 < path.stat().st_size <= limit:
        raise ValueError('Cover exceeds the size limit or is empty.')
    with path.open('rb') as stream:
        header = stream.read(32)
        fmt = image_format(header)
    # Cheap raster header bounds before loading native code. Qt verifies the
    # full format and dimensions again in the application.
    dimensions = None
    if fmt == b'png':
        if len(header) < 24 or header[12:16] != b'IHDR':
            raise ValueError('Invalid PNG header.')
        dimensions = struct.unpack('>II', header[16:24])
    elif fmt == b'bmp' and len(header) >= 26:
        dib_size = struct.unpack_from('<I', header, 14)[0]
        if dib_size >= 40:
            w, h = struct.unpack_from('<ii', header, 18)
            dimensions = (w, abs(h))
    if dimensions and (min(dimensions) <= 0 or max(dimensions) > MAX_DIMENSION or dimensions[0] * dimensions[1] > MAX_PIXELS):
        raise ValueError('Invalid or oversized cover image.')
    try:
        from PySide6.QtGui import QImageReader
        from PySide6.QtCore import QSize, Qt
    except ModuleNotFoundError as exc:
        if exc.name != 'PySide6':
            raise
        if target_size is not None:
            raise
        return fmt, None
    reader = QImageReader(str(path), fmt)
    reader.setAutoDetectImageFormat(False)
    reader.setDecideFormatFromContent(False)
    reader.setAutoTransform(True)
    size = reader.size()
    if (not size.isValid() or min(size.width(), size.height()) <= 0 or
            max(size.width(), size.height()) > MAX_DIMENSION or size.width() * size.height() > MAX_PIXELS):
        raise ValueError('Invalid or oversized cover image.')
    if target_size is not None:
        reader.setScaledSize(size.scaled(QSize(target_size.width()*2, target_size.height()*2), Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise ValueError('Unsupported or damaged cover image.')
    return fmt, image


def parse_https(url):
    if (not isinstance(url, str) or len(url) > 8192 or '\\' in url or
            any(ord(c) <= 32 or ord(c) == 127 for c in url)):
        raise ValueError('Invalid cover URL.')
    parts = urlsplit(url)
    if (parts.scheme.lower() != 'https' or not parts.hostname or
            parts.username is not None or parts.password is not None or
            parts.port not in (None, 443) or '%' in parts.hostname):
        raise ValueError('Only HTTPS cover URLs on port 443 without credentials are allowed.')
    host = parts.hostname.rstrip('.').encode('idna').decode('ascii').lower()
    if not host or host == 'localhost' or host.endswith(('.localhost', '.local', '.internal', '.home.arpa')):
        raise ValueError('Local network cover URLs are not allowed.')
    return parts, host


def public_ip(value):
    address = ipaddress.ip_address(value)
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        elif (address.sixtofour is not None or address.teredo is not None or
              address in ipaddress.ip_network('64:ff9b::/96') or address in ipaddress.ip_network('64:ff9b:1::/48') or
              address in ipaddress.ip_network('2001::/23')):
            raise ValueError('Transition network addresses are not allowed.')
    if not address.is_global or address.is_multicast or address.is_reserved or address.is_loopback or address.is_link_local:
        raise ValueError('Local, private or special-use cover addresses are not allowed.')
    return str(address)


def resolve_public(host):
    # Reject mixed public/private answers. Use the checked numeric IP for the
    # actual connection rather than resolving the hostname a second time.
    answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not answers:
        raise ValueError('Cover host could not be resolved.')
    return list(dict.fromkeys(public_ip(item[4][0]) for item in answers))


class PublicHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, address, timeout):
        super().__init__(host, 443, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            # Certificate and SNI use the original hostname, not the pinned IP.
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def fetch_cover(url, output, *, user_agent):
    if os.environ.get('SHELFY_OFFLINE', '').lower() in ('1', 'true', 'yes'):
        raise ValueError('Cover downloads are disabled in offline mode.')
    deadline = time.monotonic() + NETWORK_TIMEOUT
    for hop in range(MAX_REDIRECTS + 1):
        parts, host = parse_https(url)
        addresses = resolve_public(host)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('Cover download timed out.')
        connection = PublicHTTPSConnection(host, addresses[0], min(10, remaining))
        try:
            target = quote(parts.path or '/', safe="/%:@!$&'()*+,;=-._~")
            if parts.query:
                target += '?' + quote(parts.query, safe="/%?:@!$&'()*+,;=-._~[]")
            connection.request('GET', target, headers={'User-Agent': user_agent, 'Accept': 'image/png,image/jpeg,image/bmp,image/webp', 'Accept-Encoding': 'identity', 'Connection': 'close'})
            with connection.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    location = response.getheader('Location')
                    if not location or hop == MAX_REDIRECTS:
                        raise ValueError('Too many or invalid cover redirects.')
                    url = urljoin(url, location)
                    continue
                if response.status != 200:
                    raise ValueError(f'Cover server returned HTTP {response.status}.')
                encoding = response.getheader('Content-Encoding', 'identity').lower().strip()
                if encoding != 'identity':
                    raise ValueError('Compressed HTTP cover responses are not allowed.')
                length = response.getheader('Content-Length')
                if length is not None and (not length.isdecimal() or int(length) > MAX_COVER_BYTES):
                    raise ValueError('Cover exceeds the 12 MiB limit.')
                total = 0
                while True:
                    if time.monotonic() >= deadline:
                        raise TimeoutError('Cover download timed out.')
                    chunk = response.read1(65536)
                    if not chunk:
                        if length is not None and total != int(length):
                            raise ValueError('Incomplete cover download.')
                        return
                    total += len(chunk)
                    if total > MAX_COVER_BYTES:
                        raise ValueError('Cover exceeds the 12 MiB limit.')
                    output.write(chunk)
        finally:
            connection.close()
    raise ValueError('Too many cover redirects.')
