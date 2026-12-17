#!/usr/bin/env python3
"""Offline Ed25519 catalogue and release signing. Never distribute private keys."""
import argparse
import hashlib
import os
from pathlib import Path

os.environ['CRYPTOGRAPHY_OPENSSL_NO_LEGACY'] = '1'
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def payload(kind, path):
    if kind == 'manifest':
        if path.stat().st_size > 4096:
            raise ValueError('Oversized checksum manifest')
        return b'Bypasser manifest v1\0' + path.read_bytes()
    if kind == 'catalogue':
        return b'Bypasser catalogue v1\0' + path.read_bytes()
    with path.open('rb') as source:
        return b'Bypasser release v1\0' + hashlib.file_digest(source, 'sha512').digest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['generate', 'sign', 'verify'])
    parser.add_argument('key', type=Path)
    parser.add_argument('kind', choices=['catalogue', 'release', 'manifest'], nargs='?')
    parser.add_argument('file', type=Path, nargs='?')
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == 'generate':
        if args.kind:
            parser.error('generate requires only a new key path')
        seed = os.urandom(32)
        public = Ed25519PrivateKey.from_private_bytes(seed).public_key()
        with args.key.open('xb') as out:
            out.write(b'Bypasser Ed25519 private v1\0' + seed)
        with Path(str(args.key) + '.pub').open('xb') as out:
            out.write(public.public_bytes(Encoding.Raw, PublicFormat.Raw))
        return
    if not args.file:
        parser.error('specify a kind and file')
    data = payload(args.kind, args.file)
    sig = Path(str(args.file) + '.sig')
    if args.action == 'sign':
        if args.key.stat().st_mode & 0o077:
            parser.error('private key must not be group or world accessible')
        secret = args.key.read_bytes()
        prefix = b'Bypasser Ed25519 private v1\0'
        if not secret.startswith(prefix):
            parser.error('not a Bypasser private key')
        signer = Ed25519PrivateKey.from_private_bytes(secret[len(prefix):])
        with sig.open('xb') as out:
            out.write(signer.sign(data))
    else:
        Ed25519PublicKey.from_public_bytes(args.key.read_bytes()).verify(sig.read_bytes(), data)
        print('Signature verified:', args.file)


if __name__ == '__main__':
    main()
