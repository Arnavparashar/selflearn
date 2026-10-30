"""Tests for huntloop.data.download."""

from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import httpx
import pytest
import yaml

from huntloop.data.download import (
    DownloadError,
    download_datasets,
    extract_archive,
    load_manifest,
)


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buffer.getvalue()


def _tar_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _write_manifest(path: Path, sha: str = "") -> None:
    manifest = {
        "source_base_url": "https://example.test/base/",
        "datasets": [
            {"id": "ds1", "tactic": "TA0006", "repo_path": "a/b/ds1.zip", "sha256": sha},
        ],
    }
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")


def _client(payload: bytes, calls: list[str] | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        return httpx.Response(200, content=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_download_writes_hash_and_extracts(tmp_path: Path) -> None:
    payload = _zip_bytes({"data.json": b'{"a": 1}\n'})
    manifest = tmp_path / "datasets.yaml"
    _write_manifest(manifest)
    calls: list[str] = []
    done = download_datasets(manifest, tmp_path / "raw", _client(payload, calls))
    assert done == ["ds1"]
    assert calls == ["https://example.test/base/a/b/ds1.zip"]
    assert (tmp_path / "raw" / "ds1" / "data.json").read_bytes() == b'{"a": 1}\n'
    assert load_manifest(manifest).datasets[0].sha256 == hashlib.sha256(payload).hexdigest()


def test_second_run_skips_matching_file(tmp_path: Path) -> None:
    payload = _zip_bytes({"data.json": b"x"})
    manifest = tmp_path / "datasets.yaml"
    _write_manifest(manifest)
    download_datasets(manifest, tmp_path / "raw", _client(payload))
    calls: list[str] = []
    done = download_datasets(manifest, tmp_path / "raw", _client(payload, calls))
    assert done == []
    assert calls == []


def test_hash_mismatch_raises(tmp_path: Path) -> None:
    manifest = tmp_path / "datasets.yaml"
    _write_manifest(manifest, sha="0" * 64)
    with pytest.raises(DownloadError, match="Hash mismatch"):
        download_datasets(manifest, tmp_path / "raw", _client(_zip_bytes({"a": b"1"})))
    assert not (tmp_path / "raw" / "ds1.zip").exists()


def test_http_error_raises(tmp_path: Path) -> None:
    manifest = tmp_path / "datasets.yaml"
    _write_manifest(manifest)
    client = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(404)))
    with pytest.raises(DownloadError, match="Download failed"):
        download_datasets(manifest, tmp_path / "raw", client)


def test_single_dataset_selection(tmp_path: Path) -> None:
    manifest = tmp_path / "datasets.yaml"
    _write_manifest(manifest)
    with pytest.raises(KeyError):
        download_datasets(manifest, tmp_path / "raw", _client(b""), dataset_id="missing")


@pytest.mark.parametrize(
    "name", ["../evil.txt", "/abs/evil.txt", "a/../../evil.txt", "C:/evil.txt"]
)
def test_zip_path_traversal_rejected(tmp_path: Path, name: str) -> None:
    archive = tmp_path / "bad.zip"
    archive.write_bytes(_zip_bytes({"ok.txt": b"fine", name: b"bad"}))
    dest = tmp_path / "out"
    with pytest.raises(DownloadError, match="Unsafe"):
        extract_archive(archive, dest)
    assert not (dest / "ok.txt").exists()
    assert not (tmp_path / "evil.txt").exists()


def test_tar_extracts_and_rejects_traversal(tmp_path: Path) -> None:
    good = tmp_path / "good.tar.gz"
    good.write_bytes(_tar_bytes({"sub/data.json": b"{}"}))
    written = extract_archive(good, tmp_path / "out")
    assert written == [tmp_path / "out" / "sub" / "data.json"]

    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(_tar_bytes({"../evil.txt": b"bad"}))
    with pytest.raises(DownloadError, match="Unsafe"):
        extract_archive(bad, tmp_path / "out2")


def test_tar_rejects_symlink(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tf:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        tf.addfile(info)
    archive = tmp_path / "link.tar.gz"
    archive.write_bytes(buffer.getvalue())
    with pytest.raises(DownloadError, match="Unsupported archive member"):
        extract_archive(archive, tmp_path / "out")


def test_unknown_format_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "x.rar"
    archive.write_bytes(b"")
    with pytest.raises(DownloadError, match="Unsupported archive format"):
        extract_archive(archive, tmp_path / "out")


def test_zip_with_directory_entries(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.mkdir("folder")
        zf.writestr("folder/a.txt", b"a")
    archive = tmp_path / "d.zip"
    archive.write_bytes(buffer.getvalue())
    written = extract_archive(archive, tmp_path / "out")
    assert written == [tmp_path / "out" / "folder" / "a.txt"]
