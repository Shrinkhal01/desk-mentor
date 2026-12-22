"""DOWNLOAD: gets a model once, checks that the file is right, and unpacks only what we need."""

import hashlib
import shutil
import tarfile

import requests

from .errors import MentorError
from .settings import PROJECT_FOLDER

MODELS = PROJECT_FOLDER / "models"
PIECE = 1024 * 1024
ROOM_NEEDED = 1.5 * 1024 ** 3  # bytes on the disk, for the package and its files


def get_package(address, checksum, name, needed_files, size):
    """Download the package called name, and put its needed files into models/name."""
    MODELS.mkdir(exist_ok=True)
    if shutil.disk_usage(MODELS).free < ROOM_NEEDED:
        raise MentorError("Your disk is almost full. Please make 1.5 GB of space first.")
    package = MODELS / "download.part"
    print(f"Getting {name} ({size}). This happens only once.")
    try:
        if save(address, package) != checksum:
            raise MentorError("The downloaded file is broken. Please try again.")
        print("Unpacking...")
        unpack(package, name, needed_files)
    except (requests.RequestException, OSError, tarfile.TarError) as error:
        raise MentorError(f"I could not get it. ({error})")
    finally:
        package.unlink(missing_ok=True)


def save(address, package):
    """Save the file, show how far it is, and return its checksum."""
    checksum = hashlib.sha256()
    done = 0
    with requests.get(address, stream=True, timeout=60) as reply:
        reply.raise_for_status()
        total = int(reply.headers.get("Content-Length", 0))
        with open(package, "wb") as file:
            for piece in reply.iter_content(PIECE):
                file.write(piece)
                checksum.update(piece)
                done += len(piece)
                if total:
                    print(f"\r  {done * 100 // total}%", end="", flush=True)
    print()
    return checksum.hexdigest()


def unpack(package, name, needed_files):
    folder = MODELS / name
    folder.mkdir(exist_ok=True)
    missing = {f"{name}/{file}": file for file in needed_files}
    with tarfile.open(package) as archive:
        for item in archive:
            file = missing.pop(item.name.removeprefix("./"), None)
            if file:
                # Give it the real name only when it is complete. Then a stop in the middle is safe.
                unfinished = folder / f"{file}.part"
                with archive.extractfile(item) as source, open(unfinished, "wb") as target:
                    shutil.copyfileobj(source, target, PIECE)
                unfinished.replace(folder / file)
    if missing:
        raise MentorError("The package does not have all its files.")
