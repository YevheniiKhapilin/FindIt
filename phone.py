"""Private network opt-in. The root signing key is never written to disk."""

import base64
import datetime as dt
import io
import ipaddress
import os
import secrets
import socket
import threading
import time
from pathlib import Path

import qrcode
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

DATA = Path(os.getenv("FINDIT_DATA", Path.home() / ".findit")) / "phone"


def certificate(ip):
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    public = DATA / "FindIt.cer"
    chain, private = DATA / "chain.pem", DATA / "server.key"
    now = dt.datetime.now(dt.timezone.utc)
    if public.exists() and chain.exists() and private.exists():
        leaf = x509.load_pem_x509_certificate(chain.read_bytes())
        addresses = leaf.extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        ).value
        if x509.IPAddress(
            ip
        ) in addresses and leaf.not_valid_after_utc > now + dt.timedelta(days=1):
            return public, chain, private

    def name(value):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, value)])

    def build(subject, issuer, key, ca):
        return (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=90))
            .add_extension(
                x509.BasicConstraints(ca=ca, path_length=0 if ca else None),
                critical=True,
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
            )
            .add_extension(
                x509.KeyUsage(True, False, False, False, False, ca, ca, False, False),
                True,
            )
        )

    root_key = ec.generate_private_key(ec.SECP256R1())
    key = ec.generate_private_key(ec.SECP256R1())
    issuer = name(f"FindIt local {ip} {secrets.token_hex(3)}")
    root = build(issuer, issuer, root_key, True).sign(root_key, hashes.SHA256())
    leaf = (
        build(name(str(ip)), issuer, key, False)
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()),
            False,
        )
        .sign(root_key, hashes.SHA256())
    )
    public.write_bytes(root.public_bytes(serialization.Encoding.DER))
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    private.chmod(0o600)
    chain.write_bytes(
        leaf.public_bytes(serialization.Encoding.PEM)
        + root.public_bytes(serialization.Encoding.PEM)
    )
    return public, chain, private


def local_address():
    import psutil

    networks = [
        ipaddress.ip_network(n)
        for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
    ]
    for name, addresses in sorted(
        psutil.net_if_addrs().items(), key=lambda x: not x[0].startswith("en")
    ):
        if name.startswith(("utun", "bridge", "docker", "veth", "lo")):
            continue
        for address in addresses:
            if address.family == socket.AF_INET:
                ip = ipaddress.ip_address(address.address)
                if any(ip in n for n in networks):
                    return ip
    raise ValueError("Connect to a private Wi-Fi network and try again.")


class Phone:
    server = None
    host = None
    token = None

    def start(self, app):
        if not self.server:
            ip = local_address()
            self.public, chain, key = certificate(ip)
            sock = socket.socket()
            sock.bind((str(ip), 0))
            self.host = f"{ip}:{sock.getsockname()[1]}"
            self.token = secrets.token_urlsafe(32)
            config = uvicorn.Config(
                app,
                log_level="error",
                lifespan="off",
                proxy_headers=False,
                ws_max_size=8_000_000,
                ws_max_queue=1,
                ssl_certfile=chain,
                ssl_keyfile=key,
            )
            self.server = uvicorn.Server(config)
            threading.Thread(
                target=self.server.run, kwargs={"sockets": [sock]}, daemon=True
            ).start()
            for _ in range(100):
                if self.server.started:
                    break
                time.sleep(0.025)
            else:
                self.stop()
                raise ValueError("Could not start phone sharing.")
        buf = io.BytesIO()
        qrcode.make(f"https://{self.host}/#{self.token}", box_size=6).save(
            buf, format="PNG"
        )
        return dict(host=self.host, qr=base64.b64encode(buf.getvalue()).decode())

    def stop(self):
        if self.server:
            self.server.should_exit = True
        self.server = self.host = self.token = None
