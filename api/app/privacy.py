import hashlib
from typing import Optional


def ip_hash(ip_address: Optional[str]) -> Optional[str]:
    """
    Hash IP address for privacy.
    Never store plaintext IPs.
    """
    if not ip_address:
        return None

    # Use a simple but consistent hash
    # In production, consider adding a salt per deployment
    return hashlib.sha256(ip_address.encode()).hexdigest()[:16]
