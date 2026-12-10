"""Storage abstraction supporting local filesystem and private Vercel Blob storage."""

import asyncio
import uuid
from pathlib import Path
from typing import Optional, Tuple

from app.config import UPLOAD_DIR, settings


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _use_vercel_blob() -> bool:
    return bool((settings.BLOB_READ_WRITE_TOKEN or "").strip())


def save_uploaded_bytes(
    safe_filename: str,
    content: bytes,
    mime_type: str = "application/octet-stream",
    upload_dir: Optional[Path] = None,
) -> str:
    """Persist uploaded bytes to private Vercel Blob (when configured) or local disk."""
    if _use_vercel_blob():
        from vercel import blob

        async def _put():
            return await blob.put_blob(
                f"records/{safe_filename}",
                content,
                access="private",
                content_type=mime_type,
                add_random_suffix=False,
            )

        res = _run_async(_put())
        return str(res.url)

    target_dir = upload_dir or UPLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    dest_path = target_dir / safe_filename
    dest_path.write_bytes(content)
    return str(dest_path)


def read_stored_bytes(stored_path: str) -> bytes:
    """Read stored file bytes from private Vercel Blob or local disk."""
    if stored_path.startswith("http://") or stored_path.startswith("https://"):
        from vercel import blob

        async def _get():
            result = await blob.get_blob(stored_path, access="private")
            return bytes(result.body)

        return _run_async(_get())

    return Path(stored_path).read_bytes()


def materialize_local_file(
    stored_path: str,
    orig_name: str = "document.bin",
    temp_dir: Optional[Path] = None,
) -> Tuple[str, bool]:
    """Ensure a local file path exists for OCR/PDF parsing. Returns (path, should_cleanup)."""
    if stored_path.startswith("http://") or stored_path.startswith("https://"):
        data = read_stored_bytes(stored_path)
        ext = Path(orig_name).suffix.lower() or ".bin"
        base_dir = temp_dir or UPLOAD_DIR
        base_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = base_dir / f"_tmp_{uuid.uuid4().hex}{ext}"
        tmp_path.write_bytes(data)
        return str(tmp_path), True

    return stored_path, False


def delete_stored_file(stored_path: str) -> None:
    """Remove stored file from Vercel Blob or local disk."""
    if not stored_path:
        return
    if stored_path.startswith("http://") or stored_path.startswith("https://"):
        if _use_vercel_blob():
            from vercel import blob

            async def _del():
                await blob.delete_blob(stored_path)

            try:
                _run_async(_del())
            except Exception:
                pass
        return

    path = Path(stored_path)
    if path.exists():
        try:
            path.unlink()
        except Exception:
            pass
