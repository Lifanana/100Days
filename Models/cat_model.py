"""Data models for the offline 100Days cat repository.

These models match Data/cats.json (repository schema version 1).
They do not access the internet, read files, or modify the repository.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Mapping


def _required_text(data: Mapping[str, Any], key: str) -> str:
    """Read a required, non-empty string from a JSON record."""
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid field: {key}")
    return value


def _optional_text(data: Mapping[str, Any], key: str) -> str | None:
    """Allow missing and null metadata from the source API."""
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"Expected a string or null for: {key}")
    return value


def _positive_int(data: Mapping[str, Any], key: str) -> int:
    value = data.get(key)
    if type(value) is not int or value <= 0:
        raise ValueError(f"Expected a positive integer for: {key}")
    return value


@dataclass(frozen=True, slots=True)
class CatImage:
    """One image entry, with a path relative to the project root."""

    id: str
    path: str
    width: int
    height: int
    source: str = ""
    source_url: str = ""
    license: Any = None
    sha256: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CatImage":
        """Create an image model from an entry in cats.json."""
        if not isinstance(data, Mapping):
            raise ValueError("Image entry must be a JSON object")

        path = _required_text(data, "path")
        # The downloader stores portable, project-relative POSIX paths.
        parts = PurePosixPath(path).parts
        if (
            "\\" in path
            or ":" in path
            or PurePosixPath(path).is_absolute()
            or ".." in parts
            or len(parts) < 3
            or parts[:2] != ("Assets", "Cats")
        ):
            raise ValueError(f"Invalid local cat image path: {path}")

        return cls(
            id=_required_text(data, "id"),
            path=path,
            width=_positive_int(data, "width"),
            height=_positive_int(data, "height"),
            source=_optional_text(data, "source") or "",
            source_url=_optional_text(data, "source_url") or "",
            # Preserve the original license metadata, including null.
            license=data.get("license"),
            sha256=_optional_text(data, "sha256"),
        )

    @property
    def resolution(self) -> tuple[int, int]:
        """Image dimensions in pixels."""
        return self.width, self.height


@dataclass(frozen=True, slots=True)
class CatBreed:
    """One breed and its registered local images."""

    id: str
    name: str
    origin: str = ""
    description: str = ""
    temperament: str = ""
    life_span: str = ""
    breed_group: str = ""
    images: tuple[CatImage, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CatBreed":
        """Create a breed model from an entry in cats.json."""
        if not isinstance(data, Mapping):
            raise ValueError("Breed entry must be a JSON object")

        raw_images = data.get("images", [])
        if not isinstance(raw_images, list):
            raise ValueError("Breed images must be a JSON array")

        return cls(
            id=_required_text(data, "id"),
            name=_required_text(data, "name"),
            origin=_optional_text(data, "origin") or "",
            description=_optional_text(data, "description") or "",
            temperament=_optional_text(data, "temperament") or "",
            life_span=_optional_text(data, "life_span") or "",
            breed_group=_optional_text(data, "breed_group") or "",
            images=tuple(CatImage.from_dict(item) for item in raw_images),
        )

    @property
    def image_count(self) -> int:
        return len(self.images)

    @property
    def has_images(self) -> bool:
        """Whether the catalog has any image entries for this breed.

        The repository service will separately check that the files exist.
        """
        return bool(self.images)
