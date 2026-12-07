import json
import mimetypes
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile, File
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class SupabaseStorage(Storage):
    """Django Storage backend for Supabase Storage REST API (private bucket by default)."""

    def __init__(
        self,
        supabase_url: str | None = None,
        service_role_key: str | None = None,
        bucket_name: str | None = None,
        is_public: bool | None = None,
        signed_url_ttl: int | None = None,
    ):
        self.supabase_url = (supabase_url or getattr(settings, 'SUPABASE_URL', '')).rstrip('/')
        self.service_role_key = (service_role_key or getattr(settings, 'SUPABASE_SERVICE_ROLE_KEY', '')).strip()
        self.bucket_name = (bucket_name or getattr(settings, 'SUPABASE_STORAGE_BUCKET', 'saree-images')).strip()
        self.is_public = (
            is_public
            if is_public is not None
            else bool(getattr(settings, 'SUPABASE_STORAGE_PUBLIC', False))
        )
        self.signed_url_ttl = int(
            signed_url_ttl
            if signed_url_ttl is not None
            else getattr(settings, 'SUPABASE_SIGNED_URL_TTL', 3600)
        )
        self._cache_lock = threading.Lock()
        self._signed_url_cache: dict[str, tuple[str, float]] = {}

        if not self.supabase_url or not self.service_role_key or not self.bucket_name:
            raise ImproperlyConfigured(
                'SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, and SUPABASE_STORAGE_BUCKET must be configured to use SupabaseStorage.'
            )

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            'Authorization': f'Bearer {self.service_role_key}',
            'apikey': self.service_role_key,
        }
        if extra:
            headers.update(extra)
        return headers

    def _encode_path(self, name: str) -> str:
        clean = name.lstrip('/').replace('\\', '/')
        return '/'.join(quote(part, safe='') for part in clean.split('/') if part)

    def _request(
        self,
        method: str,
        path: str,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: int = 20,
    ) -> tuple[int, bytes]:
        url = f'{self.supabase_url}/storage/v1{path}'
        req = Request(url, data=data, headers=self._auth_headers(headers), method=method)
        try:
            with urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except HTTPError as exc:
            body = exc.read()
            if exc.code == 404:
                return 404, body
            raise OSError(f'Supabase Storage API error ({exc.code}) for {path}') from None
        except URLError as exc:
            raise OSError(f'Unable to reach Supabase Storage: {exc.reason}') from None

    def _open(self, name: str, mode: str = 'rb') -> File:
        encoded = self._encode_path(name)
        status, content = self._request('GET', f'/object/authenticated/{self.bucket_name}/{encoded}')
        if status == 404:
            raise FileNotFoundError(f'File not found in Supabase Storage: {name}')
        return ContentFile(content, name=name)

    def _save(self, name: str, content: File) -> str:
        clean_name = name.lstrip('/').replace('\\', '/')
        encoded = self._encode_path(clean_name)
        content.seek(0)
        raw_bytes = content.read()
        content_type, _ = mimetypes.guess_type(clean_name)
        if not content_type:
            content_type = 'application/octet-stream'

        self._request(
            'POST',
            f'/object/{self.bucket_name}/{encoded}',
            data=raw_bytes,
            headers={
                'Content-Type': content_type,
                'x-upsert': 'true',
            },
        )
        with self._cache_lock:
            self._signed_url_cache.pop(clean_name, None)
        return clean_name

    def delete(self, name: str) -> None:
        if not name:
            return
        clean_name = name.lstrip('/').replace('\\', '/')
        encoded = self._encode_path(clean_name)
        self._request('DELETE', f'/object/{self.bucket_name}/{encoded}')
        with self._cache_lock:
            self._signed_url_cache.pop(clean_name, None)

    def exists(self, name: str) -> bool:
        if not name:
            return False
        encoded = self._encode_path(name)
        status, _ = self._request('GET', f'/object/info/authenticated/{self.bucket_name}/{encoded}')
        return status == 200

    def url(self, name: str) -> str:
        if not name:
            return ''
        clean_name = name.lstrip('/').replace('\\', '/')
        encoded = self._encode_path(clean_name)

        if self.is_public:
            return f'{self.supabase_url}/storage/v1/object/public/{self.bucket_name}/{encoded}'

        now = time.monotonic()
        with self._cache_lock:
            cached = self._signed_url_cache.get(clean_name)
            if cached and cached[1] > now:
                return cached[0]

        payload = json.dumps({'expiresIn': self.signed_url_ttl}).encode('utf-8')
        _, body = self._request(
            'POST',
            f'/object/sign/{self.bucket_name}/{encoded}',
            data=payload,
            headers={'Content-Type': 'application/json'},
        )
        data = json.loads(body.decode('utf-8'))
        signed_path = data.get('signedURL') or data.get('signedUrl') or ''
        if not signed_path:
            raise OSError('Supabase Storage did not return a signedURL.')

        if signed_path.startswith('http://') or signed_path.startswith('https://'):
            full_url = signed_path
        elif signed_path.startswith('/storage/v1/'):
            full_url = f'{self.supabase_url}{signed_path}'
        else:
            full_url = f'{self.supabase_url}/storage/v1{signed_path}'

        cache_ttl = max(30, self.signed_url_ttl - 120)
        with self._cache_lock:
            self._signed_url_cache[clean_name] = (full_url, now + cache_ttl)
        return full_url
