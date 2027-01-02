"""Preview or back up unregistered local cat image files.

Preview: py Tools/cleanup_cat_repository.py
Apply:   py Tools/cleanup_cat_repository.py --apply

No files are permanently deleted. The catalog is never modified.
"""

import argparse
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from Services.cat_repository_service import CatRepositoryService, RepositoryError

IMAGE_EXTENSIONS = {".webp", ".jpg", ".jpeg", ".png", ".gif", ".bmp"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up unregistered cat images")
    parser.add_argument("--apply", action="store_true",
                        help="Move unregistered files to a new backup directory")
    args = parser.parse_args()

    repo = CatRepositoryService(PROJECT_ROOT)
    try:
        repo.load()
        if repo.total_images == 0 or repo.get_missing_images():
            raise RepositoryError("Catalog has no images or missing registered files. Cleanup aborted.")
        assets = repo.assets_path.resolve()
        if assets != repo.assets_path or not assets.is_relative_to(PROJECT_ROOT):
            raise RepositoryError("Assets/Cats must be a regular project directory.")

        registered = {
            str(repo.get_image_path(image.id).resolve()).casefold()
            for breed in repo.get_breeds(available_only=False)
            for image in repo.get_images(breed.id, available_only=False)
        }

        candidates = []
        for path in repo.assets_path.rglob("*"):
            if path.suffix.lower() not in IMAGE_EXTENSIONS or not path.is_file():
                continue
            resolved = path.resolve()
            if str(resolved).casefold() in registered:
                continue
            # Never move linked files or follow linked directories.
            if path.is_symlink() or resolved != path or not resolved.is_relative_to(assets):
                print(f"Skipped linked or unsafe path: {path}")
                continue
            candidates.append(path)
        candidates.sort()
    except (RepositoryError, OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}")
        return 1

    print("=" * 54)
    print("100DaysProject - CAT REPOSITORY CLEANUP")
    print("Mode:", "APPLY" if args.apply else "PREVIEW")
    print(f"Registered images protected: {repo.total_images}")
    print(f"Unregistered image files: {len(candidates)}")
    for path in candidates:
        print(f"  {path.relative_to(PROJECT_ROOT)}")

    if not candidates:
        print("Nothing to move. Repository unchanged.")
        return 0

    if not args.apply:
        print("\nPreview only. No files were moved.")
        print("Run again with --apply to move these files into a new backup folder.")
        return 0

    moved = 0
    try:
        parent = PROJECT_ROOT / "Backups" / "CatImages"
        if parent.resolve() != parent:
            raise ValueError("Backup path must not contain symbolic links.")
        parent.mkdir(parents=True, exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix="cleanup_", dir=parent))
        print(f"\nBackup folder: {backup}")
        for path in candidates:
            # Preserve the original breed/file layout; use a fresh destination.
            if path.resolve() != path or str(path.resolve()).casefold() in registered:
                raise ValueError(f"Unsafe or registered path: {path}")
            target = backup / path.relative_to(repo.assets_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                raise FileExistsError(target)
            path.rename(target)
            moved += 1
            print(f"  Moved: {path.relative_to(PROJECT_ROOT)}")
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}")
        print(f"Moved before stopping: {moved}/{len(candidates)}")
        print("Already moved files remain in the backup directory.")
        return 1

    print(f"\nMoved to backup: {moved}/{len(candidates)}")
    print("Registered images and cats.json were not modified.")
    print("Status: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
