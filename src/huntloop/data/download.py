"""Download and safely extract OTRF Security Datasets (PRD D1; PRD section 5.1).

The manifest in ``config/datasets.yaml`` lists each dataset with its SHA-256. On first download
the hash is written back to the manifest; any later difference raises, so the data cannot change
silently. Data is never redistributed: it is fetched into the gitignored ``data/`` folder.
"""

from __future__ import annotations

import hashlib
import tarfile
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

import httpx
import yaml
from pydantic import BaseModel, ConfigDict


class DownloadError(Exception):
    """Raised when a dataset cannot be fetched, verified or extracted."""


class DatasetEntry(BaseModel):
    """One dataset in the manifest."""

    model_config = ConfigDict(extra="forbid")

    id: str
    tactic: str
    repo_path: str
    sha256: str = ""


class Manifest(BaseModel):
    """The dataset manifest file."""

    model_config = ConfigDict(extra="forbid")

    source_base_url: str
    datasets: list[DatasetEntry]

    def get(self, dataset_id: str) -> DatasetEntry:
        """Look up a dataset by id.

        Args:
            dataset_id: The dataset id.

        Returns:
            The matching entry.

        Raises:
            KeyError: If the id is not in the manifest.
        """
        for entry in self.datasets:
            if entry.id == dataset_id:
                return entry
        msg = f"Unknown dataset: {dataset_id}"
        raise KeyError(msg)


def load_manifest(path: Path) -> Manifest:
    """Read the dataset manifest.

    Args:
        path: Manifest YAML file.

    Returns:
        The parsed manifest.
    """
    return Manifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def save_manifest(path: Path, manifest: Manifest) -> None:
    """Write the manifest back, keeping key order.

    Args:
        path: Manifest YAML file.
        manifest: The manifest to write.
    """
    text = yaml.safe_dump(manifest.model_dump(), sort_keys=False)
    path.write_text(text, encoding="utf-8", newline="\n")


def sha256_file(path: Path) -> str:
    """Hash a file.

    Returns:
        SHA-256 hex digest of the file contents.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_target(dest: Path, member_name: str) -> Path:
    """Resolve an archive member to a path inside ``dest``.

    Raises:
        DownloadError: If the name is absolute or contains ``..``.
    """
    posix, windows = PurePosixPath(member_name), PureWindowsPath(member_name)
    unsafe = (
        posix.is_absolute()
        or windows.is_absolute()
        or windows.drive != ""
        or ".." in posix.parts
        or ".." in windows.parts
        or member_name.startswith(("/", "\\"))
    )
    if unsafe:
        msg = f"Unsafe archive member path: {member_name!r}"
        raise DownloadError(msg)
    return dest.joinpath(*posix.parts)


def extract_archive(archive: Path, dest: Path) -> list[Path]:
    """Extract a ``.zip`` or ``.tar.gz`` file, rejecting unsafe members.

    Args:
        archive: Archive file.
        dest: Directory to extract into (created if needed).

    Returns:
        The extracted file paths.

    Raises:
        DownloadError: If a member has an absolute path or ``..``, is a link, or the format is
            not supported.
    """
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            infos = zf.infolist()
            targets = [_safe_target(dest, info.filename) for info in infos]  # validate all first
            for info, target in zip(infos, targets, strict=True):
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))
                written.append(target)
    elif archive.name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive, "r:gz") as tf:
            members = tf.getmembers()
            targets = [_safe_target(dest, member.name) for member in members]
            for member, target in zip(members, targets, strict=True):
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isreg():
                    msg = f"Unsupported archive member type: {member.name!r}"
                    raise DownloadError(msg)
                handle = tf.extractfile(member)
                if handle is None:  # pragma: no cover - isreg members always have a file object
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(handle.read())
                written.append(target)
    else:
        msg = f"Unsupported archive format: {archive.name}"
        raise DownloadError(msg)
    return written


def download_datasets(
    manifest_path: Path,
    raw_dir: Path,
    client: httpx.Client,
    dataset_id: str | None = None,
) -> list[str]:
    """Download, verify and extract the datasets in the manifest.

    Archives already present with a matching hash are not downloaded again. The first download of
    a dataset records its hash in the manifest; later downloads must match it.

    Args:
        manifest_path: Dataset manifest YAML.
        raw_dir: Folder for archives; each dataset extracts to ``raw_dir/<id>/``.
        client: HTTP client used for downloads.
        dataset_id: Restrict to one dataset.

    Returns:
        Ids of the datasets that were downloaded (not skipped).

    Raises:
        DownloadError: On HTTP failure, hash mismatch or unsafe archive.
    """
    manifest = load_manifest(manifest_path)
    entries = [manifest.get(dataset_id)] if dataset_id else manifest.datasets
    raw_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[str] = []

    for entry in entries:
        archive = raw_dir / PurePosixPath(entry.repo_path).name
        extract_dir = raw_dir / entry.id
        if not (archive.is_file() and entry.sha256 and sha256_file(archive) == entry.sha256):
            url = manifest.source_base_url.rstrip("/") + "/" + entry.repo_path
            try:
                response = client.get(url)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                msg = f"Download failed for {entry.id}: {exc}"
                raise DownloadError(msg) from exc
            digest = hashlib.sha256(response.content).hexdigest()
            if entry.sha256 and digest != entry.sha256:
                msg = f"Hash mismatch for {entry.id}: expected {entry.sha256}, got {digest}"
                raise DownloadError(msg)
            archive.write_bytes(response.content)
            if not entry.sha256:
                entry.sha256 = digest
                save_manifest(manifest_path, manifest)
            downloaded.append(entry.id)
        if not (extract_dir.is_dir() and any(extract_dir.iterdir())):
            extract_archive(archive, extract_dir)
    return downloaded
