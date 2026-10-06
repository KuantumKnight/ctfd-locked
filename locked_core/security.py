import hashlib
import hmac
import ipaddress
import secrets
import socket
from urllib.parse import urlsplit

from cryptography.fernet import Fernet


class Vault:
    def __init__(self, encryption_key, digest_key):
        self.cipher = Fernet(encryption_key.encode())
        if len(digest_key) < 32:
            raise ValueError("LOCKED_DIGEST_KEY must contain at least 32 characters")
        self.digest_key = digest_key.encode()

    def encrypt(self, value):
        return self.cipher.encrypt(value.encode()).decode()

    def decrypt(self, value):
        return self.cipher.decrypt(value.encode()).decode()

    def digest(self, value):
        return hmac.new(self.digest_key, value.encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def new_flag():
        return "CTF{" + secrets.token_hex(24) + "}"


def public_destination(url, allowed_hosts):
    """Resolve only approved HTTPS destinations; transport must pin this address."""
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Webhook must be an HTTPS URL on port 443 without credentials")
    if parsed.hostname not in allowed_hosts:
        raise ValueError("Webhook hostname is not in LOCKED_WEBHOOK_HOSTS")
    addresses = {
        item[4][0]
        for item in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    }
    if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
        raise ValueError("Webhook must resolve exclusively to public addresses")
    return parsed, sorted(addresses)[0]
