"""Pure stable IDs for detached native checkpoint graph nodes."""
import hashlib
import json


def owned_node_ref(path):
    """Return a deterministic synthetic graph reference for a canonical path."""
    encoded = json.dumps(path, ensure_ascii=True, separators=(",", ":"))
    return ("owned-node", hashlib.sha256(encoded.encode("ascii")).hexdigest())
