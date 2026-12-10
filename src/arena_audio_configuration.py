"""Validated Arena-only audio configuration for local playback and Saves."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re


SLOT_IDS = (
    "player_hit", "arena_hit", "player_below_zero", "arena_below_zero",
)
MAX_ASSET_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 4 * MAX_ASSET_BYTES
DEFAULT_FILENAMES = {
    "player_hit": "player-hit.wav",
    "arena_hit": "arena-hit.wav",
    "player_below_zero": "player-below-zero.wav",
    "arena_below_zero": "arena-below-zero.wav",
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def validate_filename(value: str) -> str:
    if (type(value) is not str or not value or len(value) > 255
            or value in (".", "..") or "/" in value or "\\" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError("Sound filename must be a simple display name without path characters.")
    return value


def validate_wav(data: bytes) -> bytes:
    """Validate the supported mono signed 16-bit PCM RIFF/WAVE subset."""
    if type(data) is not bytes or not 44 <= len(data) <= MAX_ASSET_BYTES:
        raise ValueError("PCM WAV must be nonempty and no larger than 5 MiB.")
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("Choose an uncompressed PCM WAV file.")
    riff_size = int.from_bytes(data[4:8], "little")
    if riff_size + 8 != len(data):
        raise ValueError("The WAV RIFF length does not match the file contents.")
    offset = 12
    fmt = None
    data_length = 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("The WAV file has a truncated chunk header.")
        name = data[offset:offset + 4]
        size = int.from_bytes(data[offset + 4:offset + 8], "little")
        body = offset + 8
        end = body + size
        if end > len(data):
            raise ValueError("The WAV file has a truncated chunk.")
        if name == b"fmt ":
            if fmt is not None or size < 16:
                raise ValueError("The WAV format chunk is missing, repeated, or malformed.")
            fmt = (
                int.from_bytes(data[body:body + 2], "little"),
                int.from_bytes(data[body + 2:body + 4], "little"),
                int.from_bytes(data[body + 4:body + 8], "little"),
                int.from_bytes(data[body + 8:body + 12], "little"),
                int.from_bytes(data[body + 12:body + 14], "little"),
                int.from_bytes(data[body + 14:body + 16], "little"),
            )
        elif name == b"data":
            if data_length:
                raise ValueError("The WAV must contain one audio data chunk.")
            data_length = size
        offset = end + (size & 1)
    if offset != len(data) or fmt is None or not data_length:
        raise ValueError("The WAV must have complete format and nonempty audio data chunks.")
    encoding, channels, rate, byte_rate, align, bits = fmt
    if (encoding != 1 or channels != 1 or rate not in (44100, 48000)
            or bits != 16 or align != 2 or byte_rate != rate * align
            or data_length % align):
        raise ValueError("WAV must be mono, signed 16-bit PCM at 44.1 or 48 kHz.")
    return data


def default_configuration() -> dict[str, dict[str, object]]:
    root = Path(__file__).resolve().parent.parent / "examples" / "arena_assets" / "audio"
    configuration = {}
    for slot, filename in DEFAULT_FILENAMES.items():
        data = validate_wav((root / filename).read_bytes())
        configuration[slot] = {
            "filename": filename,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "is_default": True,
            "data": data,
        }
    return configuration


def configuration_manifest(configuration: dict) -> dict[str, dict[str, object]]:
    return {slot: {key: row[key] for key in ("filename", "sha256", "size", "is_default")}
            for slot, row in configuration.items()}


def validate_configuration_manifest(manifest: object, assets: object) -> dict:
    if type(manifest) is not dict or set(manifest) != set(SLOT_IDS):
        raise ValueError("Saved Arena audio configuration must contain exactly four sound slots.")
    if type(assets) is not dict:
        raise ValueError("Saved Arena audio asset table is malformed.")
    if len(assets) > 4:
        raise ValueError("Saved Arena audio asset table has too many entries.")
    total = 0
    clean = {}
    for digest, data in assets.items():
        if type(digest) is not str or not _SHA256.fullmatch(digest):
            raise ValueError("Saved Arena audio asset identity is malformed.")
        validate_wav(data)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Saved Arena audio asset digest does not match its contents.")
        total += len(data)
        clean[digest] = data
    if total > MAX_TOTAL_BYTES:
        raise ValueError("Saved Arena audio assets exceed the aggregate 20 MiB limit.")
    restored = {}
    for slot in SLOT_IDS:
        row = manifest[slot]
        if (type(row) is not dict or set(row) != {"filename", "sha256", "size", "is_default"}
                or type(row["is_default"]) is not bool or type(row["size"]) is not int
                or row["size"] < 44):
            raise ValueError(f"Saved Arena audio slot {slot} is malformed.")
        filename = validate_filename(row["filename"])
        digest = row["sha256"]
        if type(digest) is not str or not _SHA256.fullmatch(digest) or digest not in clean:
            raise ValueError(f"Saved Arena audio slot {slot} has no matching asset.")
        data = clean[digest]
        if len(data) != row["size"]:
            raise ValueError(f"Saved Arena audio slot {slot} size does not match its asset.")
        restored[slot] = {**row, "filename": filename, "data": data}
    return restored
