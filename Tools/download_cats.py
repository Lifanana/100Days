
import argparse
import os
import json
import hashlib
from collections import Counter, defaultdict
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageOps


# ==========================================
# Configuration
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

ASSETS_DIR = BASE_DIR / "Assets" / "Cats"
DATA_DIR = BASE_DIR / "Data"
JSON_PATH = DATA_DIR / "cats.json"

API_URL = "https://api.thecatapi.com/v1"
API_KEY = os.getenv("CAT_API_KEY", "").strip()

IMAGES_PER_BREED = 10
MIN_WIDTH = 600
MIN_HEIGHT = 600
MAX_IMAGE_SIZE = 1600
WEBP_QUALITY = 90

MAX_ATTEMPTS = 10
MAX_API_RETRIES = 3
REQUEST_DELAY = 0.5
IMAGE_DELAY = 0.2

# None = process all available breeds.
TARGET_BREEDS = None
REPORT_PATH = DATA_DIR / "download_report.json"
DIAGNOSTIC_NAMES = {"american ringtail", "aegean", "american curl", "bambino", "chausie"}

session = requests.Session()
session.headers.update({
    "x-api-key": API_KEY
})

downloaded_hashes = set()
downloaded_ids = set()


# ==========================================
# API
# ==========================================

def api_get(endpoint, params=None):

    for attempt in range(MAX_API_RETRIES):

        try:
            response = session.get(
                f"{API_URL}/{endpoint}",
                params=params,
                timeout=30
            )

        except (requests.ConnectionError,
                requests.Timeout):

            if attempt == MAX_API_RETRIES - 1:
                raise

            wait_time = 2 ** (attempt + 1)

            print(
                f"Connection error. "
                f"Retrying in {wait_time}s..."
            )

            time.sleep(wait_time)
            continue

        # Handle rate limits and temporary server errors.
        if response.status_code == 429 or (
            500 <= response.status_code < 600
        ):

            if attempt == MAX_API_RETRIES - 1:
                response.raise_for_status()

            try:
                wait_time = max(
                    1,
                    int(response.headers.get(
                        "Retry-After", 30
                    ))
                )
            except ValueError:
                wait_time = 30

            print(
                f"API status {response.status_code}. "
                f"Retrying in {wait_time}s..."
            )

            time.sleep(wait_time)
            continue

        if not response.ok:

            print(
                f"API Error: {response.status_code}"
            )

            print(f"Details: {response.text}")

        response.raise_for_status()

        return response.json()

    raise RuntimeError("API retry limit reached.")


def get_breeds():

    return api_get("breeds")


def get_breed_images(breed_id, page=None, ordered=True):

    params = {"breed_ids": breed_id, "limit": 10}
    if page is not None:
        params["page"] = page
        if ordered:
            params["order"] = "ASC"
    return api_get("images/search", params=params)


# ==========================================
# Repository management
# ==========================================

def create_repository():

    return {
        "version": 1,
        "category": "cats",
        "total_breeds": 0,
        "total_images": 0,
        "breeds": []
    }


def load_repository():

    if not JSON_PATH.exists():

        print("Creating new repository.")

        return create_repository()

    print("Loading existing repository...")

    with open(
        JSON_PATH,
        "r",
        encoding="utf-8"
    ) as file:

        repository = json.load(file)

    if (
        repository.get("version") != 1
        or repository.get("category") != "cats"
        or not isinstance(
            repository.get("breeds"), list
        )
    ):

        raise ValueError(
            "Unsupported repository structure."
        )

    print(
        f"Existing breeds: "
        f"{len(repository['breeds'])}"
    )

    print(
        f"Existing images: "
        f"{sum(len(b['images']) for b in repository['breeds'])}"
    )

    return repository


def update_repository_totals(repository):

    repository["total_breeds"] = sum(
        1
        for breed in repository["breeds"]
        if breed["images"]
    )

    repository["total_images"] = sum(
        len(breed["images"])
        for breed in repository["breeds"]
    )


def save_repository(repository):

    update_repository_totals(repository)

    # Atomic save prevents a partially written JSON file.
    temp_path = JSON_PATH.with_suffix(".json.tmp")

    with open(
        temp_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            repository,
            file,
            ensure_ascii=False,
            indent=4
        )

    os.replace(temp_path, JSON_PATH)


def validate_existing_repository(repository):

    print("\nValidating existing images...")

    valid_count = 0
    invalid_count = 0

    for breed in repository["breeds"]:

        valid_images = []

        for image in breed["images"]:

            image_path = BASE_DIR / image["path"]

            if not image_path.is_file():

                print(
                    f"  Missing: {image['path']}"
                )

                invalid_count += 1
                continue

            try:

                with Image.open(image_path) as source:

                    width, height = source.size

                    source.verify()

                if (
                    width < MIN_WIDTH
                    or height < MIN_HEIGHT
                ):

                    invalid_count += 1
                    continue

            except (OSError, ValueError):

                print(
                    f"  Invalid: {image['path']}"
                )

                invalid_count += 1
                continue

            image_id = image["id"]
            image_hash = image.get("sha256")

            if image_id in downloaded_ids:

                invalid_count += 1
                continue

            if (
                image_hash
                and image_hash in downloaded_hashes
            ):

                invalid_count += 1
                continue

            downloaded_ids.add(image_id)

            if image_hash:

                downloaded_hashes.add(image_hash)

            valid_images.append(image)

            valid_count += 1

        breed["images"] = valid_images

    update_repository_totals(repository)

    print(f"Valid existing images: {valid_count}")
    print(f"Invalid entries: {invalid_count}")
    return invalid_count


def get_or_create_breed(repository, breed):

    breed_id = breed["id"]

    for existing in repository["breeds"]:

        if existing["id"] == breed_id:

            return existing

    result = {
        "id": breed_id,
        "name": breed["name"],
        "origin": breed.get("origin", ""),
        "description": breed.get("description", ""),
        "temperament": breed.get("temperament", ""),
        "life_span": breed.get("life_span", ""),
        "breed_group": breed.get("breed_group", ""),
        "images": []
    }

    repository["breeds"].append(result)

    return result


# ==========================================
# Image processing
# ==========================================

def inspect_image(image_data, breed_id, dry_run, candidate_hashes):
    """Inspect actual decoded pixels; do not write files in diagnostic mode."""
    image_id = str(image_data.get("id", ""))
    image_url = image_data.get("url")
    detail = {"id": image_id, "source_url": image_url}
    # IDs are used as file names; disallow unexpected path components.
    if not image_id or not all(c.isascii() and (c.isalnum() or c in "_-") for c in image_id):
        return None, dict(detail, reason="invalid_image_id")
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        return None, dict(detail, reason="missing_or_invalid_url")
    if image_id in downloaded_ids:
        return None, dict(detail, reason="already_in_repository")

    output_path = ASSETS_DIR / breed_id / f"{image_id}.webp"
    temp_path = output_path.with_suffix(".webp.tmp")
    try:
        # No API credentials are sent to the image host.
        response = requests.get(image_url, timeout=30)
        response.raise_for_status()
        with Image.open(BytesIO(response.content)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        detail["original_size"] = list(image.size)
        if image.width < MIN_WIDTH or image.height < MIN_HEIGHT:
            return None, dict(detail, reason="low_resolution")
        image.thumbnail((MAX_IMAGE_SIZE, MAX_IMAGE_SIZE), Image.Resampling.LANCZOS)
        detail["resized_size"] = list(image.size)
        if image.width < MIN_WIDTH or image.height < MIN_HEIGHT:
            return None, dict(detail, reason="low_resized_resolution")
        image_hash = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
        if image_hash in downloaded_hashes or image_hash in candidate_hashes:
            return None, dict(detail, reason="duplicate_content")

        # Preserve unindexed images left by earlier runs; do not overwrite them.
        if output_path.exists():
            return None, dict(detail, reason="unindexed_file_exists")

        if not dry_run:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                image.save(temp_path, format="WEBP", quality=WEBP_QUALITY, method=6)
                os.replace(temp_path, output_path)
            finally:
                if temp_path.exists():
                    temp_path.unlink()
            downloaded_ids.add(image_id)
            downloaded_hashes.add(image_hash)

        candidate_hashes.add(image_hash)
        result = {
            "id": image_id,
            "path": output_path.relative_to(BASE_DIR).as_posix(),
            "width": image.width,
            "height": image.height,
            "source": "The Cat API",
            "source_url": image_url,
            "license": image_data.get("license"),
            "sha256": image_hash,
        }
        return result, dict(detail, reason="eligible" if dry_run else "saved")

    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else None
        return None, dict(detail, reason="image_http_error", http_status=status,
                          error=str(error))
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        return None, dict(detail, reason="image_processing_error", error=str(error))


def process_breed(repository, breed, dry_run, report):
    breed_id = str(breed["id"])
    if not breed_id or not all(c.isascii() and (c.isalnum() or c in "_-") for c in breed_id):
        report["stop_reason"] = "invalid_breed_id"
        return
    existing = next((b for b in repository["breeds"] if b["id"] == breed_id), None)
    count = len(existing["images"]) if existing else 0
    report.update(existing_images=count, final_images=count, requests=[], candidates=[])
    if not dry_run and count >= IMAGES_PER_BREED:
        report["stop_reason"] = "already_complete"
        return

    # Compare the V3 request with explicit pagination, without mime_types
    # or limit=20 (both were part of the previous rejected request).
    plans = [("baseline", None, True), ("baseline_repeat", None, True)]
    plans += [("page", page, True) for page in range(MAX_ATTEMPTS)]
    seen_ids = set()
    candidate_hashes = set()
    accepted = 0
    repeated_pages = 0
    pagination_ordered = True

    def request_batch(kind, page, ordered):
        entry = {"mode": kind, "page": page, "order": "ASC" if page is not None and ordered else None}
        report["requests"].append(entry)
        try:
            images = get_breed_images(breed_id, page, ordered)
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            entry["status"] = status
            entry["error"] = error.response.text[:1000] if error.response is not None else str(error)
            if status in (400, 404):
                return None
            raise
        if not isinstance(images, list):
            raise ValueError("Image search did not return a list")
        entry.update(status=200, returned=len(images),
                     image_ids=[str(i.get("id", "")) for i in images])
        return images

    for kind, page, ordered in plans:
        if not dry_run and count + accepted >= IMAGES_PER_BREED:
            report["stop_reason"] = "target_reached"
            break
        images = request_batch(kind, page, pagination_ordered if page is not None else ordered)
        if images is None and kind == "page" and pagination_ordered:
            pagination_ordered = False
            images = request_batch("page_without_order", page, False)
        if images is None:
            if kind == "page":
                report["stop_reason"] = "pagination_rejected"
                break
            continue

        novel = 0
        for image_data in images:
            if not dry_run and count + accepted >= IMAGES_PER_BREED:
                break
            image_id = str(image_data.get("id", ""))
            if image_id in seen_ids:
                report["candidates"].append({"id": image_id, "reason": "repeated_in_api_response"})
                continue
            seen_ids.add(image_id)
            novel += 1
            result, detail = inspect_image(image_data, breed_id, dry_run, candidate_hashes)
            report["candidates"].append(detail)
            print(f"  {image_id}: {detail['reason']}")
            if result:
                accepted += 1
                if not dry_run:
                    if existing is None:
                        existing = get_or_create_breed(repository, breed)
                    existing["images"].append(result)
                    save_repository(repository)
                    report["final_images"] = count + accepted
            if detail["reason"] not in ("already_in_repository",):
                time.sleep(IMAGE_DELAY)
        report["requests"][-1]["new_unique_ids"] = novel
        if kind == "page":
            repeated_pages = repeated_pages + 1 if novel == 0 else 0
            if repeated_pages >= 2:
                report["stop_reason"] = "two_pages_without_new_ids"
                break
        time.sleep(REQUEST_DELAY)
    else:
        report["stop_reason"] = "request_budget_exhausted"
    report["unique_ids_seen"] = len(seen_ids)
    report["reason_counts"] = dict(Counter(c["reason"] for c in report["candidates"]))
    report["eligible_new_images" if dry_run else "added_images"] = accepted
    print(f"  Unique IDs: {len(seen_ids)} | {'Eligible' if dry_run else 'Added'}: {accepted}")
    print(f"  Reasons: {report['reason_counts']}")


# ==========================================
# Progress
# ==========================================

def format_duration(seconds):

    seconds = int(seconds)

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{seconds:02d}"
    )


def print_progress(
    repository,
    selected_breeds,
    processed,
    start_time
):

    selected_ids = {
        breed["id"]
        for breed in selected_breeds
    }

    selected_results = [
        breed
        for breed in repository["breeds"]
        if breed["id"] in selected_ids
    ]

    total_images = sum(
        min(
            len(breed["images"]),
            IMAGES_PER_BREED
        )
        for breed in selected_results
    )

    target_images = (
        len(selected_breeds)
        * IMAGES_PER_BREED
    )

    percentage = (
        total_images / target_images * 100
        if target_images else 0
    )

    elapsed = time.monotonic() - start_time

    print("-" * 50)

    print(
        f"Breeds processed: "
        f"{processed}/{len(selected_breeds)}"
    )

    print(
        f"Images: {total_images}/{target_images}"
    )

    print(f"Progress: {percentage:.1f}%")

    print(
        f"Elapsed: {format_duration(elapsed)}"
    )

    print("-" * 50)


# ==========================================
# Summary
# ==========================================

def print_summary(
    repository,
    selected_breeds,
    start_time
):

    update_repository_totals(repository)

    breed_map = {
        breed["id"]: breed
        for breed in repository["breeds"]
    }

    incomplete_breeds = []

    for breed in selected_breeds:

        result = breed_map.get(breed["id"])

        count = (
            len(result["images"])
            if result else 0
        )

        if count < IMAGES_PER_BREED:

            incomplete_breeds.append(
                (breed["name"], count)
            )

    print("\n" + "=" * 50)
    print("DOWNLOAD SUMMARY - V4")
    print("=" * 50)

    print(
        f"Total breeds: "
        f"{repository['total_breeds']}"
    )

    print(
        f"Total images: "
        f"{repository['total_images']}"
    )

    print(
        f"Incomplete breeds: "
        f"{len(incomplete_breeds)}"
    )

    print(
        f"Total time: "
        f"{format_duration(time.monotonic() - start_time)}"
    )

    print(f"Repository: {JSON_PATH}")

    if incomplete_breeds:

        print("\nBreeds requiring more images:")

        for name, count in incomplete_breeds:

            print(
                f"  {name}: "
                f"{count}/{IMAGES_PER_BREED}"
            )

        print(
            "\nInspect download_report.json before requesting more images."
        )

    else:

        print(
            "\nDOWNLOAD COMPLETED SUCCESSFULLY"
        )


# ==========================================
# Main
# ==========================================

def save_report(report):
    temp = REPORT_PATH.with_suffix(".json.tmp")
    with temp.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
    os.replace(temp, REPORT_PATH)


def main():
    parser = argparse.ArgumentParser(description="100Days Cat Downloader V4")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--diagnostic", action="store_true", help="Read-only test (default)")
    modes.add_argument("--full", action="store_true", help="Download missing images for all breeds")
    args = parser.parse_args()
    dry_run = not args.full

    if not API_KEY:
        print("ERROR: CAT_API_KEY is not configured.")
        return 1
    start_time = time.monotonic()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 50)
    print("100 Days Project - Cat Image Downloader V4")
    print("Mode:", "DIAGNOSTIC (no repository writes)" if dry_run else "FULL DOWNLOAD")
    print("=" * 50)
    downloaded_ids.clear()
    downloaded_hashes.clear()
    try:
        if dry_run and not JSON_PATH.is_file():
            raise ValueError("cats.json is missing; run from the existing project.")
        repository = load_repository()
        initial_images = sum(len(b["images"]) for b in repository["breeds"])
        invalid = validate_existing_repository(repository)
        if invalid:
            raise ValueError(f"{invalid} existing entries failed validation. No changes saved; investigate first.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Repository error: {error}")
        return 1

    report = {
        "version": 4,
        "mode": "diagnostic" if dry_run else "full",
        "initial_images": initial_images,
        "minimum_width": MIN_WIDTH,
        "minimum_height": MIN_HEIGHT,
        "max_image_size": MAX_IMAGE_SIZE,
        "status": "running",
        "duplicate_breed_names": [],
        "breeds": [],
    }
    try:
        breeds = get_breeds()
        if not isinstance(breeds, list):
            raise ValueError("Breed endpoint did not return a list.")
        name_groups = defaultdict(list)
        for breed in breeds:
            name_groups[breed["name"].strip().casefold()].append(
                {"id": breed["id"], "name": breed["name"]})
        report["available_breeds"] = len(breeds)
        report["duplicate_breed_names"] = [items for items in name_groups.values() if len(items) > 1]
        selected_breeds = [b for b in breeds if b["name"].strip().casefold() in DIAGNOSTIC_NAMES] if dry_run else breeds
        # Report separately for both Chausie IDs if both exist.
        if dry_run:
            report["missing_diagnostic_names"] = sorted(DIAGNOSTIC_NAMES - {
                b["name"].strip().casefold() for b in selected_breeds})
        report["selected_breeds"] = len(selected_breeds)
        print(f"Available breeds: {len(breeds)} | Selected: {len(selected_breeds)}")
        for index, breed in enumerate(selected_breeds, 1):
            print(f"\n[{index}/{len(selected_breeds)}] {breed['name']} ({breed['id']})")
            entry = {"id": breed["id"], "name": breed["name"]}
            report["breeds"].append(entry)
            process_breed(repository, breed, dry_run, entry)
            save_report(report)
        report["status"] = "completed"
    except KeyboardInterrupt:
        report["status"] = "interrupted_by_user"
    except (requests.RequestException, OSError, ValueError, KeyError, TypeError) as error:
        report["status"] = "error"
        report["error"] = str(error)
        print(f"Error: {error}")
    finally:
        update_repository_totals(repository)
        report["final_images"] = repository["total_images"]
        report["final_breeds"] = repository["total_breeds"]
        report["elapsed_seconds"] = round(time.monotonic() - start_time, 2)
        save_report(report)
        print("\n" + "=" * 50)
        print("DIAGNOSTIC SUMMARY - V4" if dry_run else "DOWNLOAD SUMMARY - V4")
        print("Status:", report["status"])
        print("Total images:", report["final_images"])
        print("Total breeds:", report["final_breeds"])
        print("Images added:", report["final_images"] - initial_images)
        print("Report:", REPORT_PATH)
        if dry_run:
            print("cats.json and Assets/Cats were not modified.")
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
