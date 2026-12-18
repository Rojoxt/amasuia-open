"""Firma Ed25519 del manifiesto de modelos (T64).

Uso:
    python scripts/sign_models.py models.yaml --key <privkey-hex>
    python scripts/sign_models.py --genkey          # par nuevo dev

Produce `models.yaml.sig` (firma hex sobre los bytes del archivo) —
súbela junto al yaml a `models/` del bucket. La pubkey se configura
como MODELS_PUBKEY en api y agente (un canal alterado no pasa).
"""

import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)


def main() -> int:
    if "--genkey" in sys.argv:
        sk = Ed25519PrivateKey.generate()
        priv = sk.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        ).hex()
        pub = sk.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        ).hex()
        print(f"privkey (guardar offline): {priv}")
        print(f"pubkey  (MODELS_PUBKEY):  {pub}")
        return 0

    manifest = next(
        (a for a in sys.argv[1:] if not a.startswith("--")), None
    )
    if not manifest or "--key" not in sys.argv:
        print(__doc__)
        return 1
    key_hex = sys.argv[sys.argv.index("--key") + 1]
    data = Path(manifest).read_bytes()
    sk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(key_hex))
    sig = sk.sign(data).hex()
    out = Path(manifest + ".sig")
    out.write_text(sig)
    print(f"firma → {out} ({len(sig)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
