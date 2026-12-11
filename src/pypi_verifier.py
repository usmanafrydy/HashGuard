"""Compare a local distribution with the SHA-256 published for that filename on PyPI."""

from dataclasses import dataclass
from pathlib import Path
import re
from urllib.parse import quote

import requests

from src.file_hasher import hash_file


class VerificationError(ValueError):
    """The registry or the local file could not establish a comparison."""


@dataclass(frozen=True)
class PackageCheck:
    filename: str
    api_url: str
    local_sha256: str
    published_sha256: str

    @property
    def matches(self):
        return self.local_sha256 == self.published_sha256


def suggest_release(filename):
    """Pre-fill editable project and version fields from common distribution filenames."""
    if filename.endswith(".whl"):
        fields = filename[:-4].split("-")
        if len(fields) in (5, 6):
            return fields[0].replace("_", "-"), fields[1]
    for extension in (".tar.gz", ".zip"):
        if filename.endswith(extension):
            name, separator, version = filename[:-len(extension)].rpartition("-")
            if separator and name and version[:1].isdigit():
                return name.replace("_", "-"), version
    return "", ""


def release_url(project, version):
    project, version = project.strip(), version.strip()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", project):
        raise VerificationError("Enter the project name shown on PyPI, for example idna.")
    if not re.fullmatch(r"[vV]?[0-9][A-Za-z0-9.!+_-]*", version):
        raise VerificationError("Enter a release version, for example 3.10.")
    name = re.sub(r"[-_.]+", "-", project).lower()
    return f"https://pypi.org/pypi/{name}/{quote(version, safe='')}/json"


def published_sha256(url, filename):
    """Read the release's artifact digest for the exact distribution filename."""
    try:
        response = requests.get(url, headers={"Accept": "application/json"}, timeout=(4, 8),
                                allow_redirects=False)
    except requests.Timeout as error:
        raise VerificationError("PyPI took too long to respond. Try again.") from error
    except requests.RequestException as error:
        raise VerificationError("Could not reach PyPI. Check your connection and retry.") from error

    if response.status_code == 404:
        raise VerificationError("PyPI could not find that project and version.")
    if response.status_code == 429:
        raise VerificationError("PyPI is limiting requests. Wait before retrying.")
    if response.status_code != 200:
        raise VerificationError(f"PyPI returned HTTP {response.status_code}. Check the release and retry.")
    try:
        data = response.json()
    except ValueError as error:
        raise VerificationError("PyPI returned unreadable JSON.") from error
    files = data.get("urls") if isinstance(data, dict) else None
    if not isinstance(files, list):
        raise VerificationError("The PyPI response has no release file list.")
    matches = [row for row in files if isinstance(row, dict) and row.get("filename") == filename]
    if not matches:
        raise VerificationError("This filename is not listed for that release. Check the original filename and version.")
    if len(matches) != 1:
        raise VerificationError("PyPI returned multiple records for this filename.")
    digests = matches[0].get("digests")
    value = digests.get("sha256") if isinstance(digests, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[A-Fa-f0-9]{64}", value):
        raise VerificationError("PyPI did not provide a valid SHA-256 for this file.")
    return value.lower()


def verify_package(file_path, project, version):
    path = Path(file_path)
    url = release_url(project, version)
    if not path.is_file():
        raise VerificationError("Choose an existing, readable distribution file.")
    expected = published_sha256(url, path.name)
    actual = hash_file(path)
    return PackageCheck(path.name, url, actual, expected)
