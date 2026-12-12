"""Checks the deployed system from outside, the way a browser or a sensor node sees it.

Usage (in Lab5/deploy, after deploy.ps1):  python check.py
Prints one line per check and exits with 1 if any check fails.
Only the Python standard library is used.
"""

import argparse
import http.client
import json
import socket
import ssl
import subprocess
import sys
import time
import uuid
import warnings
from collections import Counter
from pathlib import Path

DEMO_EMAIL = "owner@demo.vineyard.ua"
DEMO_PASSWORD = "Demo-Vine-2026"
WOKWI_HOST = "host.wokwi.internal"
TIMEOUT_S = 10
# The login zone allows a burst of 5 (nginx.conf); 12 quick attempts must hit the limit.
LOGIN_ATTEMPTS = 12
DATABASE_PORT = 5432
DEPLOY_DIR = Path(__file__).parent
SECONDS_PER_DAY = 86400

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"


class Target:
    """Where the system is published and how to trust its certificate."""

    def __init__(self, host: str, https_port: int, http_port: int, ca_file: Path) -> None:
        self.host = host
        self.https_port = https_port
        self.http_port = http_port
        self.ca_file = ca_file

    def tls_context(self, version: ssl.TLSVersion | None = None) -> ssl.SSLContext:
        context = ssl.create_default_context(cafile=str(self.ca_file))
        if version is not None:
            context.minimum_version = version
            context.maximum_version = version
        return context

    def request(
        self, method: str, path: str, body: dict | None = None, headers: dict | None = None
    ) -> tuple[int, dict, bytes]:
        connection = http.client.HTTPSConnection(
            self.host, self.https_port, timeout=TIMEOUT_S, context=self.tls_context()
        )
        try:
            payload = json.dumps(body).encode() if body is not None else None
            all_headers = {"Content-Type": "application/json"} if payload else {}
            all_headers.update(headers or {})
            connection.request(method, path, body=payload, headers=all_headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()


def check_certificate(target: Target) -> tuple[str, str]:
    with socket.create_connection((target.host, target.https_port), TIMEOUT_S) as raw:
        with target.tls_context().wrap_socket(raw, server_hostname=target.host) as tls:
            certificate = tls.getpeercert()
            protocol = tls.version()
    names = [value for kind, value in certificate.get("subjectAltName", ()) if kind == "DNS"]
    days_left = int(
        (ssl.cert_time_to_seconds(certificate["notAfter"]) - time.time()) // SECONDS_PER_DAY
    )
    if WOKWI_HOST not in names:
        return FAIL, f"no {WOKWI_HOST} among the names {names}"
    return PASS, f"trusted, {protocol}, names {', '.join(names)}, {days_left} days left"


def check_tls12_accepted(target: Target) -> tuple[str, str]:
    # The ESP32 client speaks TLS 1.2, so this version must keep working.
    with socket.create_connection((target.host, target.https_port), TIMEOUT_S) as raw:
        context = target.tls_context(ssl.TLSVersion.TLSv1_2)
        with context.wrap_socket(raw, server_hostname=target.host) as tls:
            return PASS, f"{tls.version()}, cipher {tls.cipher()[0]}"


def check_old_tls_refused(target: Target) -> tuple[str, str]:
    # The outdated version is requested on purpose, to see the server refuse it.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context = target.tls_context(ssl.TLSVersion.TLSv1_1)
    context.set_ciphers("DEFAULT:@SECLEVEL=0")
    try:
        with socket.create_connection((target.host, target.https_port), TIMEOUT_S) as raw:
            with context.wrap_socket(raw, server_hostname=target.host) as tls:
                return FAIL, f"the server accepted {tls.version()}"
    except ssl.SSLError as error:
        if "NO_PROTOCOLS_AVAILABLE" in str(error).upper():
            # The local OpenSSL cannot even offer TLS 1.1, so the server was not asked.
            return SKIP, "this computer cannot offer TLS 1.1"
        return PASS, f"refused: {error.reason}"


def check_http_redirect(target: Target) -> tuple[str, str]:
    connection = http.client.HTTPConnection(target.host, target.http_port, timeout=TIMEOUT_S)
    try:
        connection.request("GET", "/api/v1/health")
        response = connection.getresponse()
        location = response.getheader("Location", "")
    finally:
        connection.close()
    expected = f"https://{target.host}:{target.https_port}/api/v1/health"
    if response.status == 301 and location == expected:
        return PASS, f"301 -> {location}"
    return FAIL, f"{response.status} -> {location!r}"


def check_health(target: Target) -> tuple[str, str]:
    status, _, body = target.request("GET", "/api/v1/health")
    data = json.loads(body)
    if status == 200 and data.get("status") == "ok" and data.get("database") == "ok":
        return PASS, f"API and database are up, server time {data['time']}"
    return FAIL, f"{status} {body[:200]!r}"


def check_security_headers(target: Target) -> tuple[str, str]:
    _, headers, _ = target.request("GET", "/api/v1/health")
    lowered = {name.lower(): value for name, value in headers.items()}
    required = ("strict-transport-security", "x-content-type-options", "x-frame-options")
    missing = [name for name in required if name not in lowered]
    server = lowered.get("server", "")
    if missing:
        return FAIL, f"missing {', '.join(missing)}"
    if any(symbol.isdigit() for symbol in server):
        return FAIL, f"the server version is disclosed: {server}"
    return PASS, f"{', '.join(required)} present; Server: {server}"


def check_database_closed(target: Target) -> tuple[str, str]:
    # Asks Docker, not the port: another PostgreSQL on the computer may use 5432.
    result = subprocess.run(
        ["docker", "compose", "port", "db", str(DATABASE_PORT)],
        cwd=DEPLOY_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    published = result.stdout.strip()
    # Docker answers ":0" for a port that is not published.
    if result.returncode == 0 and published and not published.endswith(":0"):
        return FAIL, f"the db container publishes {DATABASE_PORT} as {published}"
    return PASS, "the db container publishes no port; only the API reaches it"


def check_login_and_read(target: Target) -> tuple[str, str]:
    status, _, body = target.request(
        "POST", "/api/v1/auth/login", {"email": DEMO_EMAIL, "password": DEMO_PASSWORD}
    )
    if status == 401:
        return SKIP, "no demo data: run scripts.seed_demo or restore a backup"
    if status != 200:
        return FAIL, f"login {status} {body[:200]!r}"
    token = json.loads(body)["access_token"]
    status, _, body = target.request(
        "GET", "/api/v1/farms", headers={"Authorization": f"Bearer {token}"}
    )
    if status != 200:
        return FAIL, f"farms {status}"
    return PASS, f"logged in as {DEMO_EMAIL}, farms visible: {len(json.loads(body))}"


def check_device_key_required(target: Target) -> tuple[str, str]:
    path = f"/api/v1/nodes/{uuid.uuid4()}/measurements:batch"
    status, _, _ = target.request("POST", path, {"records": []})
    if status == 401:
        return PASS, "a batch without X-Device-Key is refused with 401"
    return FAIL, f"got {status}"


def check_login_rate_limited(target: Target) -> tuple[str, str]:
    statuses = []
    for _ in range(LOGIN_ATTEMPTS):
        status, _, _ = target.request(
            "POST",
            "/api/v1/auth/login",
            {"email": "rate-limit-check@example.com", "password": "wrong-password"},
        )
        statuses.append(status)
    counts = ", ".join(f"{count} x {status}" for status, count in sorted(Counter(statuses).items()))
    if 429 in statuses:
        return PASS, f"{LOGIN_ATTEMPTS} quick wrong logins: {counts}; logins pause for a minute"
    return FAIL, f"no 429 among {counts}"


# The rate limit check goes last: it blocks logins from this address for a while.
CHECKS = (
    ("TLS certificate", check_certificate),
    ("TLS 1.2 for the node", check_tls12_accepted),
    ("TLS 1.1 refused", check_old_tls_refused),
    ("HTTP redirected to HTTPS", check_http_redirect),
    ("health through the proxy", check_health),
    ("security headers", check_security_headers),
    ("database not published", check_database_closed),
    ("login and data access", check_login_and_read),
    ("device key required", check_device_key_required),
    ("login rate limit", check_login_rate_limited),
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--https-port", type=int, default=8443)
    parser.add_argument("--http-port", type=int, default=8080)
    parser.add_argument("--ca", type=Path, default=Path(__file__).with_name("pki") / "ca.crt")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    target = Target(arguments.host, arguments.https_port, arguments.http_port, arguments.ca)
    results: Counter[str] = Counter()
    for title, check in CHECKS:
        try:
            result, detail = check(target)
        except (OSError, ValueError, KeyError) as error:
            result, detail = FAIL, f"{type(error).__name__}: {error}"
        results[result] += 1
        print(f"{result}  {title}: {detail}")
    print(f"\npassed {results[PASS]}, skipped {results[SKIP]}, failed {results[FAIL]}")
    return 1 if results[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
