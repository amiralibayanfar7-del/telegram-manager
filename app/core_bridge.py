import base64
import ctypes
import hashlib
import os
import platform
import webbrowser
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class RustCoreBridge:
    """Bridges Python to the Rust `tg_core` cdylib when available, with an AES-256-GCM fallback."""

    def __init__(self) -> None:
        self._lib = None
        self.using_rust = False
        self._load_library()

    def _load_library(self) -> None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sys_name = platform.system().lower()
        candidates = []
        if "windows" in sys_name:
            candidates = [
                os.path.join(base_dir, "rust_core", "target", "release", "tg_core.dll"),
                os.path.join(base_dir, "assets", "tg_core.dll"),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "tg_core.dll"),
            ]
        else:
            candidates = [
                os.path.join(base_dir, "rust_core", "target", "release", "libtg_core.so"),
                os.path.join(base_dir, "assets", "libtg_core.so"),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "libtg_core.so"),
            ]

        for path in candidates:
            if os.path.exists(path):
                try:
                    lib = ctypes.CDLL(path)
                    lib.tg_encrypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
                    lib.tg_encrypt.restype = ctypes.c_void_p
                    lib.tg_decrypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
                    lib.tg_decrypt.restype = ctypes.c_void_p
                    lib.tg_normalize_link.argtypes = [ctypes.c_char_p]
                    lib.tg_normalize_link.restype = ctypes.c_void_p
                    lib.tg_free_string.argtypes = [ctypes.c_void_p]
                    lib.tg_free_string.restype = None
                    self._lib = lib
                    self.using_rust = True
                    return
                except Exception:
                    self._lib = None
                    self.using_rust = False

    def _consume_c_str(self, ptr: Optional[int]) -> str:
        if not ptr or self._lib is None:
            return ""
        try:
            val = ctypes.cast(ptr, ctypes.c_char_p).value
            return val.decode("utf-8", errors="replace") if val else ""
        finally:
            self._lib.tg_free_string(ptr)

    @staticmethod
    def _derive_key(passphrase: str) -> bytes:
        return hashlib.sha256(b"WinAndroid_TgManager_Salt_v1:" + passphrase.encode("utf-8")).digest()

    def encrypt_secret(self, plaintext: str, passphrase: str) -> str:
        if not plaintext:
            return ""
        if self._lib is not None:
            ptr = self._lib.tg_encrypt(plaintext.encode("utf-8"), passphrase.encode("utf-8"))
            res = self._consume_c_str(ptr)
            if res:
                return res
        key = self._derive_key(passphrase)
        nonce = os.urandom(12)
        ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
        return base64.b64encode(nonce + ct).decode("ascii")

    def decrypt_secret(self, encoded: str, passphrase: str) -> str:
        if not encoded:
            return ""
        if self._lib is not None:
            ptr = self._lib.tg_decrypt(encoded.encode("utf-8"), passphrase.encode("utf-8"))
            res = self._consume_c_str(ptr)
            if res:
                return res
        try:
            raw = base64.b64decode(encoded.encode("ascii"))
            if len(raw) < 13:
                return ""
            key = self._derive_key(passphrase)
            pt = AESGCM(key).decrypt(raw[:12], raw[12:], None)
            return pt.decode("utf-8")
        except Exception:
            return ""

    def normalize_link(self, raw: str) -> str:
        if self._lib is not None:
            ptr = self._lib.tg_normalize_link(raw.encode("utf-8"))
            res = self._consume_c_str(ptr)
            if res:
                return res
        cleaned = (
            raw.strip()
            .removeprefix("https://")
            .removeprefix("http://")
            .removeprefix("t.me/")
            .removeprefix("telegram.me/")
            .lstrip("@")
            .rstrip("/")
        )
        return f"https://t.me/{cleaned}"


CORE = RustCoreBridge()


def to_tg_deep_link(link: str) -> str:
    norm = CORE.normalize_link(link)
    slug = norm.removeprefix("https://t.me/")
    if slug.startswith("+"):
        return f"tg://join?invite={slug[1:]}"
    if "/" in slug:
        parts = slug.split("/", 1)
        return f"tg://resolve?domain={parts[0]}"
    return f"tg://resolve?domain={slug}"


def open_in_telegram(link: str) -> bool:
    deep = to_tg_deep_link(link)
    try:
        if platform.system().lower() == "windows":
            os.startfile(deep)  # type: ignore[attr-defined]
            return True
    except Exception:
        pass
    try:
        return webbrowser.open(deep) or webbrowser.open(CORE.normalize_link(link))
    except Exception:
        return False
