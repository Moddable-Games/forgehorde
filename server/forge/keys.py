"""Scoped API keys for agents.

A key is made once (bin/forge-key or the Keys page), shown once, and saved in
the macOS Keychain under service `forge-agent-<name>` so the agent's owner can
read it back with `security find-generic-password -s forge-agent-<name> -w`.
ForgeHorde itself keeps only a SHA-256 hash and the scopes in data/keys.json, so
the data folder never holds a usable key.

Scopes:
  chat          talk to models, list models, save conversations
  run-tools     start tool jobs (voices, later images and the rest)
  read-outputs  read job results, outputs, conversations and the bench
  admin         make and revoke keys, read the audit log
"""
import hashlib
import json
import secrets
import subprocess
import time

from .config import DATA

SCOPES = ("chat", "run-tools", "read-outputs", "admin")
STORE = DATA / "keys.json"
PREFIX = "forge_"


def _load():
    return json.loads(STORE.read_text()) if STORE.exists() else {}


def _save(keys):
    STORE.write_text(json.dumps(keys, indent=1))
    STORE.chmod(0o600)


def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def create(name, scopes, keychain=True):
    """Make a key; returns it (the only time it is ever returned)."""
    if not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("name: letters, digits, - and _ only")
    bad = set(scopes) - set(SCOPES)
    if bad or not scopes:
        raise ValueError(f"scopes must be some of {', '.join(SCOPES)}")
    keys = _load()
    if name in keys:
        raise ValueError(f"a key named {name} exists; revoke it first")
    key = PREFIX + secrets.token_urlsafe(32)
    if keychain:
        # The key reaches the Keychain as an argument to `security` (visible to
        # local `ps` for that instant); ForgeHorde never writes it to a file or log.
        subprocess.run(["security", "add-generic-password", "-a", "forge", "-s", f"forge-agent-{name}",
                        "-l", f"ForgeHorde agent key: {name}", "-w", key, "-U"], check=True, capture_output=True)
    keys[name] = {"hash": _hash(key), "scopes": sorted(scopes), "created": time.strftime("%Y-%m-%d %H:%M"),
                  "keychain": f"forge-agent-{name}" if keychain else None, "last_used": None}
    _save(keys)
    return key


def revoke(name):
    keys = _load()
    entry = keys.pop(name, None)
    if not entry:
        raise ValueError(f"no key named {name}")
    _save(keys)
    if entry.get("keychain"):
        subprocess.run(["security", "delete-generic-password", "-s", entry["keychain"]], capture_output=True)


def listing():
    return [{"name": n, **{k: v for k, v in e.items() if k != "hash"}} for n, e in _load().items()]


def check(key):
    """Returns (name, scopes) for a valid key, else None."""
    if not key or not key.startswith(PREFIX):
        return None
    digest = _hash(key)
    keys = _load()
    for name, entry in keys.items():
        if secrets.compare_digest(entry["hash"], digest):
            entry["last_used"] = time.strftime("%Y-%m-%d %H:%M")
            _save(keys)
            return name, set(entry["scopes"])
    return None
