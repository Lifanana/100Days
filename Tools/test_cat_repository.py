"""Read-only offline audit of Data/cats.json and Assets/Cats.

Run from the project root:
    py Tools/test_cat_repository.py
Pillow is optional; install it to check decoded image integrity and sizes.
"""

import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Support direct script execution from Tools on Windows.
sys.path.insert(0, str(PROJECT_ROOT))

from Services.cat_repository_service import CatRepositoryService, RepositoryError

try:
    from PIL import Image
except ImportError:
    Image = None


def main() -> int:
    repo = CatRepositoryService(PROJECT_ROOT)
    try:
        repo.load()
    except RepositoryError as error:
        print(f"ERROR: {error}")
        return 1

    all_breeds = repo.get_breeds(available_only=False)
    available_breeds = repo.get_breeds()
    missing = repo.get_missing_images()
    missing_ids = {image.id for image in missing}
    corrupt = []
    wrong_size = []
    registered_paths = set()
    valid_images = 0
    unknown_license = 0
    hashes = Counter()

    for breed in all_breeds:
        for image in repo.get_images(breed.id, available_only=False):
            path = repo.get_image_path(image.id, require_exists=False)
            registered_paths.add(str(path).casefold())
            if image.license is None or image.license == "":
                unknown_license += 1
            if image.sha256:
                hashes[image.sha256] += 1

            if image.id in missing_ids:
                continue

            if Image is not None:
                try:
                    with Image.open(path) as source:
                        source.verify()
                    with Image.open(path) as source:
                        source.load()
                        if source.size != image.resolution:
                            wrong_size.append((image.path, image.resolution, source.size))
                            continue
                except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
                    corrupt.append((image.path, str(error)))
                    continue
            valid_images += 1

    # Detect files left over from old downloader runs without deleting them.
    image_extensions = {".webp", ".jpg", ".jpeg", ".png", ".gif", ".bmp"}
    unregistered = sorted(
        path for path in repo.assets_path.rglob("*")
        if path.is_file() and path.suffix.lower() in image_extensions
        and str(path.resolve()).casefold() not in registered_paths
    )
    duplicate_hashes = {key: count for key, count in hashes.items() if count > 1}
    print("=" * 54)
    print("100DaysProject - OFFLINE CAT REPOSITORY TEST")
    print("=" * 54)
    print(f"Catalog breed records: {len(all_breeds)}")
    print(f"Breeds with registered images: {repo.total_breeds}")
    print(f"Breeds with existing files: {len(available_breeds)}")
    print(f"Registered images: {repo.total_images}")
    print(f"Existing registered files: {repo.total_images - len(missing)}")
    print(f"Missing images: {len(missing)}")
    if Image is not None:
        print(f"Verified images: {valid_images}")
        print(f"Corrupt images: {len(corrupt)}")
        print(f"Image dimension mismatches: {len(wrong_size)}")
    else:
        print("Image decoding: SKIPPED (Pillow not installed)")
    print(f"Unregistered image files: {len(unregistered)}")
    print(f"Duplicate stored hashes: {len(duplicate_hashes)}")
    print(f"Images without license metadata: {unknown_license}")

    if missing:
        print("\nMissing files:")
        for image in missing:
            print(f"  {image.path}")
    if corrupt:
        print("\nCorrupt files:")
        for path, error in corrupt:
            print(f"  {path}: {error}")
    if wrong_size:
        print("\nDimension mismatches:")
        for path, expected, actual in wrong_size:
            print(f"  {path}: expected={expected}, actual={actual}")
    if unregistered:
        print("\nUnregistered files (not deleted):")
        for path in unregistered:
            print(f"  {path.relative_to(PROJECT_ROOT)}")

    failed = bool(missing or corrupt or wrong_size or duplicate_hashes or not valid_images)
    print("\nStatus:", "FAILED" if failed else
          "PASSED (file existence only)" if Image is None else "PASSED")
    print("Catalog and images were not modified.")
    if unknown_license:
        print("Note: Missing license metadata does not grant distribution rights.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
