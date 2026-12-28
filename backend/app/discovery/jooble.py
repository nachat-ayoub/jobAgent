"""Read-only link validation for historical Jooble records."""
from urllib.parse import urlsplit

HOST = "ma.jooble.org"
SOURCE = "jooble"


def listing_link(value):
    if not isinstance(value, str) or len(value) > 2048 or any(
        ord(ch) < 33 or ord(ch) == 127 or ch.isspace() or ch == "\\" for ch in value
    ):
        return None
    try:
        parts = urlsplit(value)
        if (parts.scheme == "https" and parts.hostname in {HOST, "jooble.org", "www.jooble.org"}
                and not parts.username and not parts.password and parts.port in {None, 443}
                and parts.path.startswith(("/desc/", "/jdp/"))):
            return value
    except ValueError:
        pass
    return None
