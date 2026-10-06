"""Create local environment secrets without printing them. Never overwrites existing files."""
import argparse
import secrets
from pathlib import Path

from cryptography.fernet import Fernet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=".env.locked")
    args = parser.parse_args()
    path = Path(args.output)
    with path.open("x", encoding="utf-8") as stream:
        stream.write("SECRET_KEY=" + secrets.token_hex(32) + "\n")
        stream.write("LOCKED_ENCRYPTION_KEY=" + Fernet.generate_key().decode() + "\n")
        stream.write("LOCKED_DIGEST_KEY=" + secrets.token_hex(32) + "\n")
        stream.write("LOCKED_SERVICE_TOKEN=" + secrets.token_urlsafe(48) + "\n")
        stream.write("MYSQL_PASSWORD=" + secrets.token_urlsafe(32) + "\n")
        stream.write("MYSQL_ROOT_PASSWORD=" + secrets.token_urlsafe(32) + "\n")
        stream.write("LOCKED_ALLOW_HTTP=1\nLOCKED_ALLOW_LOCAL_IMAGES=1\n")
        stream.write("LOCKED_PLATFORM_PUBLIC_URL=https://localhost:8444\n")
        stream.write("LOCKED_GATEWAY_DOMAIN=challenges.localhost\n")
        stream.write("LOCKED_GATEWAY_PORT=8443\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    print(f"Created {path}; keep it private and back up the encryption keys.")


if __name__ == "__main__":
    main()
