"""Encryption helpers for OAuth tokens at rest.

Gmail refresh tokens give long-lived access to a mailbox, so they are encrypted
with Fernet (AES-128-CBC + HMAC-SHA256) before being written to the database.
"""

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


class TokenCipher:
    def __init__(self, key: str):
        if not key:
            raise RuntimeError(
                "TOKEN_ENCRYPTION_KEY is not set. Generate one with: "
                'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
            )
        self._fernet = Fernet(key.encode())

    def encrypt(self, value: str | None) -> str | None:
        if value is None:
            return None
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise RuntimeError("Stored token could not be decrypted (wrong key?)") from exc


def get_cipher() -> TokenCipher:
    return TokenCipher(get_settings().token_encryption_key)
