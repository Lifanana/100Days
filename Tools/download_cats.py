
import os
import json
import hashlib
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageOps


# =========================
# Configuration
# =========================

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
MAX_ATTEMPTS = 5

# Initial test breeds
TARGET_BREEDS = [
    "mcoo",
    "ragd",
    "beng",
    "pers",
    "bsho",
]

session = requests.Session()
session.headers.update({
    "x-api-key": API_KEY
})

downloaded_hashes = set()


# =========================
# API
# =========================

def get_breeds():
    response = session.get(
        f"{API_URL}/breeds",
        timeout=30
    )

    if not response.ok:
        print(f"API Error: {response.status_code}")
        print(f"Details: {response.text}")

    response.raise_for_status()

    return response.json()


def get_breed_images(breed_id):
    """
    Retrieve images for a specific breed using
    a simplified API request.
    """

    response = session.get(
        f"{API_URL}/images/search",
        params={
            "breed_ids": breed_id,
            "limit": 10,
        },
        timeout=30
    )

    if not response.ok:
        print(f"API Error: {response.status_code}")
        print(f"Details: {response.text}")

    response.raise_for_status()

    return response.json()


# =========================
# Image processing
# =========================

def download_image(image_data, breed_id):

    image_id = image_data["id"]
    image_url = image_data["url"]

    breed_dir = ASSETS_DIR / breed_id
    breed_dir.mkdir(parents=True, exist_ok=True)

    output_path = breed_dir / f"{image_id}.webp"

    try:
        # Download without exposing the API key
        # to external image servers.
        response = requests.get(
            image_url,
            timeout=30
        )

        response.raise_for_status()

        with Image.open(
            BytesIO(response.content)
        ) as source:

            image = ImageOps.exif_transpose(source)
            image = image.convert("RGB")

        width, height = image.size

        # Reject low-resolution images.
        if width < MIN_WIDTH or height < MIN_HEIGHT:
            print(
                f"  Skipped {image_id}: "
                f"low resolution ({width}x{height})"
            )
            return None

        # Resize while preserving aspect ratio.
        image.thumbnail(
            (MAX_IMAGE_SIZE, MAX_IMAGE_SIZE),
            Image.Resampling.LANCZOS
        )

        # Generate a hash for duplicate detection.
        image_hash = hashlib.sha256(
            str(image.size).encode() +
            image.tobytes()
        ).hexdigest()

        if image_hash in downloaded_hashes:
            print(
                f"  Skipped {image_id}: duplicate"
            )
            return None

        # Save the optimized image locally.
        image.save(
            output_path,
            format="WEBP",
            quality=WEBP_QUALITY,
            method=6
        )

        downloaded_hashes.add(image_hash)

        print(
            f"  Saved {image_id}: "
            f"{image.width}x{image.height}"
        )

        return {
            "id": image_id,
            "path": output_path.relative_to(
                BASE_DIR
            ).as_posix(),
            "width": image.width,
            "height": image.height,
            "source": "The Cat API",
            "source_url": image_url,
            "license": image_data.get("license"),
            "sha256": image_hash
        }

    except Exception as error:

        print(f"  Failed {image_id}: {error}")

        return None


# =========================
# Breed processing
# =========================

def process_breed(breed):

    breed_id = breed["id"]
    breed_name = breed["name"]

    print(f"\nProcessing: {breed_name}")

    result = {
        "id": breed_id,
        "name": breed_name,
        "origin": breed.get("origin", ""),
        "description": breed.get("description", ""),
        "temperament": breed.get("temperament", ""),
        "life_span": breed.get("life_span", ""),
        "breed_group": breed.get("breed_group", ""),
        "images": []
    }

    seen_ids = set()

    # Request additional batches when necessary.
    for attempt in range(MAX_ATTEMPTS):

        if len(result["images"]) >= IMAGES_PER_BREED:
            break

        print(
            f"  Request {attempt + 1}/{MAX_ATTEMPTS}"
        )

        images = get_breed_images(breed_id)

        if not images:
            print("  No images returned.")
            break

        for image_data in images:

            if len(result["images"]) >= IMAGES_PER_BREED:
                break

            image_id = image_data["id"]

            # Skip images already processed.
            if image_id in seen_ids:
                continue

            seen_ids.add(image_id)

            image_result = download_image(
                image_data,
                breed_id
            )

            if image_result:
                result["images"].append(image_result)

            time.sleep(0.2)

        time.sleep(0.5)

    print(
        f"Completed {breed_name}: "
        f"{len(result['images'])}/{IMAGES_PER_BREED}"
    )

    return result


# =========================
# Repository
# =========================

def save_repository(repository):

    repository["total_breeds"] = len(
        repository["breeds"]
    )

    repository["total_images"] = sum(
        len(breed["images"])
        for breed in repository["breeds"]
    )

    with open(
        JSON_PATH,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            repository,
            file,
            ensure_ascii=False,
            indent=4
        )


# =========================
# Main
# =========================

def main():

    if not API_KEY:

        print("ERROR: CAT_API_KEY is not configured.")

        return

    ASSETS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    print("=" * 50)
    print("100 Days Project - Cat Image Downloader V2")
    print("=" * 50)

    try:
        breeds = get_breeds()

    except requests.RequestException as error:

        print(f"Failed to retrieve breeds: {error}")

        return

    print(f"Available breeds: {len(breeds)}")

    selected_breeds = [
        breed
        for breed in breeds
        if breed["id"] in TARGET_BREEDS
    ]

    print(f"Selected breeds: {len(selected_breeds)}")

    repository = {
        "version": 1,
        "category": "cats",
        "total_breeds": 0,
        "total_images": 0,
        "breeds": []
    }

    for breed in selected_breeds:

        try:
            breed_result = process_breed(breed)

            if breed_result["images"]:

                repository["breeds"].append(
                    breed_result
                )

        except requests.RequestException as error:

            print(
                f"Failed to process "
                f"{breed['name']}: {error}"
            )

            print("Stopping further API requests.")
            break

    # Save all successfully collected results.
    save_repository(repository)

    print("\n" + "=" * 50)
    print("DOWNLOAD SUMMARY")
    print("=" * 50)

    print(
        f"Total breeds: "
        f"{repository['total_breeds']}"
    )

    print(
        f"Total images: "
        f"{repository['total_images']}"
    )

    print(f"Repository: {JSON_PATH}")

    expected_images = (
        len(TARGET_BREEDS) * IMAGES_PER_BREED
    )

    if repository["total_images"] == expected_images:

        print("DOWNLOAD COMPLETED SUCCESSFULLY")

    else:

        print(
            f"Partial result: "
            f"{repository['total_images']}/"
            f"{expected_images} images"
        )


if __name__ == "__main__":
    main()
