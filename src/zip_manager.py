import csv
import json
import logging
import os
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import requests


class ZipNotAvailableError(RuntimeError):
    """ZIP não localizado."""


class FilesNotAvailableError(RuntimeError):
    """Pasta temporario não localizada."""


class ZipManager:
    def __init__(self, download_url: str, logger: logging.Logger) -> None:
        self.download_url = download_url
        self.logger = logger
        self._zip_path: Path | None = None
        self._tmpdir: tempfile.TemporaryDirectory | None = None

    @property
    def _tmpdir_path(self) -> Path:
        if self._tmpdir is None:
            raise FilesNotAvailableError
        return Path(self._tmpdir.name)

    def _download_file(self) -> None:
        suffix = ".zip" if self.download_url.endswith(".zip") else ".csv"
        fd, path_str = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        self._zip_path = Path(path_str)

        request = requests.get(self.download_url, stream=True, timeout=(10, 300))
        request.raise_for_status()

        self.logger.info("Baixando arquivo referente ao ano %s.", self.download_url)

        with self._zip_path.open("wb") as f:
            for chunk in request.iter_content(chunk_size=8192):
                f.write(chunk)

    def _extract_files(self) -> None:
        if self._zip_path is None:
            raise ZipNotAvailableError

        self._tmpdir = tempfile.TemporaryDirectory()

        with zipfile.ZipFile(self._zip_path) as z:
            z.extractall(self._tmpdir_path)

    def get_objects(self) -> Iterator[dict[str, Any]]:
        if self._tmpdir is None:
            raise FilesNotAvailableError

        for path in self._tmpdir_path.rglob("*.csv"):
            self.logger.info("Lendo arquivo %s.", path.name)
            with path.open("r", encoding="latin-1") as file:
                reader = csv.DictReader(file, delimiter=";", quotechar='"')
                for row in reader:
                    yield {k.strip(): v.strip() for k, v in row.items()}

    def __enter__(self) -> "ZipManager":
        self._download_file()
        if self.download_url.endswith(".zip"):
            self._extract_files()
        elif self.download_url.endswith(".csv"):
            self._tmpdir = tempfile.TemporaryDirectory()
            dst = self._tmpdir_path / "file.csv"
            self._zip_path.replace(dst)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if self._zip_path and self._zip_path.exists():
            self._zip_path.unlink()
            self._zip_path = None

        if self._tmpdir:
            self._tmpdir.cleanup()
            self._tmpdir = None

        self.logger.info("ZipManager do ano %s finalizado.", self.download_url)

        return False


def zip_factory(year: int, logger: logging.Logger) -> ZipManager:
    DOWNLOAD_URL_79_20 = (
        "https://diaad.s3.sa-east-1.amazonaws.com/sim/Mortalidade_Geral_{ano}.csv"
    )
    DOWNLOAD_URL_21 = (
        "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SIM/DO{ano}OPEN.csv"
    )
    DOWNLOAD_URL_22_23 = (
        "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SIM/DO{ano}OPEN.csv"
    )
    DOWNLOAD_URL_24_25 = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SIM/csv/DO{ano}OPEN_csv.zip"

    if year <= 2020:
        download_url = DOWNLOAD_URL_79_20.format(ano=year)
    elif year == 2021:
        download_url = DOWNLOAD_URL_21.format(ano=str(year)[:2])
    elif year in (2022, 2023):
        download_url = DOWNLOAD_URL_22_23.format(ano=str(year)[2:])
    else:
        download_url = DOWNLOAD_URL_24_25.format(ano=str(year)[2:])

    return ZipManager(download_url, logger)


if __name__ == "__main__":
    from logging import basicConfig, getLogger, StreamHandler

    basicConfig(level=logging.INFO)
    logger = getLogger("ZipManager")
    logger.addHandler(StreamHandler())

    with ZipManager(2023, logger) as zm:
        for obj in zm.get_objects():
            print(obj)
