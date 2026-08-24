"""Password hashing helpers used by authentication services."""

from pwdlib import PasswordHash


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Create a one-way Argon2 hash for database storage."""
    return password_hash.hash(password)


def verify_password(password: str, password_digest: str) -> bool:
    """Check a plain password against its stored hash."""
    return password_hash.verify(password, password_digest)
