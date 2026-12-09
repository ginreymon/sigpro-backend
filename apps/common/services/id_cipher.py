"""
Reversible, authenticated encryption of numeric ids for use in URLs (AES-256-GCM).

Token format:  "v<key version>." + base64url(nonce(12) || ciphertext || tag)

* plaintext = the id as 8 big-endian bytes
* AAD       = the resource label, so a token minted for one resource never decodes
              for another
* nonce     = random per call (tokens are NOT deterministic and never expire)
* keys      = versioned keyring from settings (ID_CIPHER_KEYS / ID_CIPHER_ACTIVE_VERSION).
              New tokens use the active version; old versions keep decoding (rotation).

Pure module: no DB, no request. Keys, ids and tokens are never logged.
"""
import base64
import binascii
import logging
import os
import re

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger(__name__)

# Single place where the resource labels allowed to be encoded/decoded are declared.
ALLOWED_RESOURCES = frozenset({"satellite"})

NONCE_SIZE = 12
KEY_SIZE = 32
MAX_ID = 2**63 - 1
_TOKEN_RE = re.compile(r"^v(\d{1,6})\.([A-Za-z0-9_-]+)$")

# Process-local key used only when DEBUG is on and no keys are configured.
_dev_keyring = None


class InvalidIdToken(Exception):
    """Token is malformed, tampered, of unknown version or for another resource.
    Deliberately carries no detail about the cause."""


class UnknownResource(Exception):
    """Resource label is not in ALLOWED_RESOURCES."""


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _parse_keys(raw: str) -> dict:
    keyring = {}
    for item in (raw or "").split(","):
        item = item.strip()
        if not item:
            continue
        version, sep, b64 = item.partition(":")
        try:
            if not sep:
                raise ValueError
            key = base64.b64decode(b64.strip(), validate=True)
            number = int(version.strip())
        except (ValueError, binascii.Error):
            raise ImproperlyConfigured("ID_CIPHER_KEYS has an invalid entry (expected '<n>:<base64 of 32 bytes>').")
        if number < 1 or len(key) != KEY_SIZE:
            raise ImproperlyConfigured("ID_CIPHER_KEYS entries need a version >= 1 and a 32-byte key.")
        keyring[number] = key
    return keyring


def _keyring_and_active() -> tuple[dict, int]:
    global _dev_keyring
    keyring = _parse_keys(getattr(settings, "ID_CIPHER_KEYS", ""))
    if not keyring:
        if not settings.DEBUG:
            raise ImproperlyConfigured("ID_CIPHER_KEYS is not configured.")
        if _dev_keyring is None:
            logger.warning("ID_CIPHER_KEYS not set: using an ephemeral key (DEBUG only).")
            _dev_keyring = {1: os.urandom(KEY_SIZE)}
        return _dev_keyring, 1
    active = getattr(settings, "ID_CIPHER_ACTIVE_VERSION", None) or max(keyring)
    if active not in keyring:
        raise ImproperlyConfigured("ID_CIPHER_ACTIVE_VERSION has no matching key in ID_CIPHER_KEYS.")
    return keyring, active


def _check_resource(resource) -> bytes:
    if resource not in ALLOWED_RESOURCES:
        raise UnknownResource()
    return resource.encode("utf-8")


def is_valid_id(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value <= MAX_ID


def encode_id(resource: str, value: int) -> str:
    aad = _check_resource(resource)
    if not is_valid_id(value):
        raise ValueError("id must be a positive integer")
    keyring, active = _keyring_and_active()
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = AESGCM(keyring[active]).encrypt(nonce, value.to_bytes(8, "big"), aad)
    return f"v{active}.{_b64e(nonce + ciphertext)}"


def decode_id(resource: str, token) -> int:
    aad = _check_resource(resource)
    if not isinstance(token, str):
        raise InvalidIdToken()
    match = _TOKEN_RE.match(token)
    if not match:
        raise InvalidIdToken()
    keyring, _ = _keyring_and_active()
    key = keyring.get(int(match.group(1)))
    if key is None:
        raise InvalidIdToken()
    try:
        blob = _b64d(match.group(2))
        if len(blob) < NONCE_SIZE + 16:
            raise InvalidIdToken()
        plain = AESGCM(key).decrypt(blob[:NONCE_SIZE], blob[NONCE_SIZE:], aad)
    except (binascii.Error, ValueError, InvalidTag):
        raise InvalidIdToken()
    value = int.from_bytes(plain, "big")
    if len(plain) != 8 or not is_valid_id(value):
        raise InvalidIdToken()
    return value
