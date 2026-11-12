"""bin/forge-key: make, list or revoke agent keys from the terminal.

    bin/forge-key new <name> <scope,scope,...> [--quiet]   scopes: chat, run-tools, read-outputs, admin
    bin/forge-key list
    bin/forge-key revoke <name>

A new key is saved in the Keychain as forge-agent-<name> and printed once
(--quiet: not printed at all; read it from the Keychain where it is used).
"""
import sys

from . import keys


def main(args):
    quiet = "--quiet" in args
    args = [a for a in args if a != "--quiet"]
    if args[:1] == ["new"] and len(args) == 3:
        key = keys.create(args[1], [s.strip() for s in args[2].split(",")])
        if quiet:
            print(f"Key for {args[1]} saved in the Keychain as forge-agent-{args[1]} (not shown).")
        else:
            print(f"Key for {args[1]} (shown once; also in the Keychain as forge-agent-{args[1]}):")
            print(key)
    elif args[:1] == ["list"]:
        for k in keys.listing():
            print(f"{k['name']:20} {','.join(k['scopes']):40} created {k['created']}  last used {k['last_used']}")
    elif args[:1] == ["revoke"] and len(args) == 2:
        keys.revoke(args[1])
        print(f"revoked {args[1]}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
