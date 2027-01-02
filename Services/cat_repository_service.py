"""Read-only access to the offline cat catalog for 100DaysProject."""

import json
from pathlib import Path

from Models.cat_model import CatBreed, CatImage


class RepositoryError(RuntimeError):
    """The local catalog is missing, malformed, or unsafe."""


class CatRepositoryService:
    """Load the catalog once and provide local image and breed lookups.

    No network, credentials, image downloads, or catalog writes are used.
    Empty breeds remain in the catalog but are excluded from available
    breeds by default. Missing files are also excluded from availability.
    """

    def __init__(self, project_root: str | Path | None = None):
        self.project_root = (
            Path(project_root).resolve()
            if project_root is not None
            else Path(__file__).resolve().parent.parent
        )
        self.catalog_path = self.project_root / "Data" / "cats.json"
        self.assets_path = self.project_root / "Assets" / "Cats"
        self._breeds: dict[str, CatBreed] = {}
        self._images: dict[str, CatImage] = {}
        self._image_to_breed: dict[str, str] = {}
        self._loaded = False

    def load(self) -> None:
        """Parse and validate the local JSON; preserve old state on failure."""
        try:
            with self.catalog_path.open(encoding="utf-8-sig") as file:
                catalog = json.load(file)
        except (OSError, ValueError) as error:
            raise RepositoryError(
                f"Cannot read catalog {self.catalog_path}: {error}"
            ) from error

        try:
            if not isinstance(catalog, dict):
                raise ValueError("Catalog must be a JSON object")
            if catalog.get("version") != 1 or catalog.get("category") != "cats":
                raise ValueError("Unsupported catalog version or category")
            if not isinstance(catalog.get("breeds"), list):
                raise ValueError("Catalog breeds must be a JSON array")

            breeds: dict[str, CatBreed] = {}
            images: dict[str, CatImage] = {}
            image_to_breed: dict[str, str] = {}
            paths: set[str] = set()

            for raw_breed in catalog["breeds"]:
                breed = CatBreed.from_dict(raw_breed)
                if breed.id in breeds:
                    raise ValueError(f"Duplicate breed ID: {breed.id}")
                breeds[breed.id] = breed

                for image in breed.images:
                    if image.id in images:
                        raise ValueError(f"Duplicate image ID: {image.id}")
                    local_path = self._resolve_path(image)
                    path_key = str(local_path).casefold()
                    if path_key in paths:
                        raise ValueError(f"Duplicate image path: {image.path}")
                    paths.add(path_key)
                    images[image.id] = image
                    image_to_breed[image.id] = breed.id

            expected_breeds = sum(breed.has_images for breed in breeds.values())
            if catalog.get("total_breeds") != expected_breeds:
                raise ValueError(
                    f"total_breeds mismatch: expected {expected_breeds}, "
                    f"catalog says {catalog.get('total_breeds')}"
                )
            if catalog.get("total_images") != len(images):
                raise ValueError(
                    f"total_images mismatch: expected {len(images)}, "
                    f"catalog says {catalog.get('total_images')}"
                )
        except (ValueError, TypeError, OSError, RuntimeError) as error:
            raise RepositoryError(f"Catalog validation failed: {error}") from error

        self._breeds = breeds
        self._images = images
        self._image_to_breed = image_to_breed
        self._loaded = True

    def _require_loaded(self) -> None:
        if not self._loaded:
            raise RepositoryError("Call load() before accessing the repository")

    def _resolve_path(self, image: CatImage) -> Path:
        path = (self.project_root / image.path).resolve()
        root = self.assets_path.resolve()
        if not root.is_relative_to(self.project_root) or not path.is_relative_to(root):
            raise ValueError(f"Image path points outside Assets/Cats: {image.path}")
        return path

    def _file_exists(self, image: CatImage) -> bool:
        try:
            return self._resolve_path(image).is_file()
        except (OSError, ValueError, RuntimeError):
            return False

    @property
    def total_images(self) -> int:
        """Registered images, including any whose files are missing."""
        self._require_loaded()
        return len(self._images)

    @property
    def total_breeds(self) -> int:
        """Number of catalog breeds with registered images."""
        self._require_loaded()
        return sum(breed.has_images for breed in self._breeds.values())

    def get_breeds(self, available_only: bool = True) -> tuple[CatBreed, ...]:
        """Return breeds in deterministic name/ID order.

        By default include only breeds with at least one existing image file.
        Images on each CatBreed are the original registered entries; use
        get_images() for a list filtered by availability.
        """
        self._require_loaded()
        breeds = sorted(self._breeds.values(), key=lambda b: (b.name.casefold(), b.id))
        if available_only:
            breeds = [b for b in breeds if any(self._file_exists(i) for i in b.images)]
        return tuple(breeds)

    def get_breed(self, breed_id: str) -> CatBreed:
        """Look up by ID, not name (the API can contain duplicate names)."""
        self._require_loaded()
        return self._breeds[breed_id]

    def get_images(self, breed_id: str, available_only: bool = True) -> tuple[CatImage, ...]:
        images = self.get_breed(breed_id).images
        if available_only:
            return tuple(image for image in images if self._file_exists(image))
        return images

    def get_image(self, image_id: str) -> CatImage:
        self._require_loaded()
        return self._images[image_id]

    def get_breed_for_image(self, image_id: str) -> CatBreed:
        self._require_loaded()
        return self.get_breed(self._image_to_breed[image_id])

    def get_image_path(self, image_id: str, require_exists: bool = True) -> Path:
        """Return an absolute local path, never a remote image URL."""
        image = self.get_image(image_id)
        path = self._resolve_path(image)
        if require_exists and not path.is_file():
            raise FileNotFoundError(f"Missing image: {image.path}")
        return path

    def get_missing_images(self) -> tuple[CatImage, ...]:
        self._require_loaded()
        return tuple(image for image in self._images.values() if not self._file_exists(image))
