#!/bin/sh
# Issues the local certificate authority (once) and the server certificate for
# nginx, and renews the server certificate before it expires.
# A public deployment would take the certificate from Let's Encrypt; this
# deployment has no public domain, so browsers and sensor nodes trust the local
# authority instead (pki/ca.crt, see README).
set -eu

PKI=/pki
CA_DAYS=3650
# 90 days and renewal 30 days ahead, as Let's Encrypt does.
SERVER_DAYS=90
RENEW_BEFORE_S=$((30 * 24 * 3600))
CHECK_EVERY_S=$((24 * 3600))
# Names under which the server is reached: the computer itself and the Wokwi
# gateway, which forwards host.wokwi.internal to this computer.
SERVER_NAMES="DNS:localhost,DNS:host.wokwi.internal,IP:127.0.0.1"

make_authority() {
    if [ -s "$PKI/ca.crt" ] && [ -s "$PKI/ca.key" ]; then
        return
    fi
    openssl req -quiet -x509 -newkey rsa:2048 -nodes -days "$CA_DAYS" \
        -keyout "$PKI/ca.key" -out "$PKI/ca.crt" -subj "/CN=LozaLab local CA" \
        -addext "basicConstraints=critical,CA:TRUE" \
        -addext "keyUsage=critical,keyCertSign,cRLSign"
    echo "certs: local certificate authority created"
}

server_certificate_is_fresh() {
    [ -s "$PKI/server.crt" ] && [ -s "$PKI/server.key" ] &&
        openssl x509 -checkend "$RENEW_BEFORE_S" -noout -in "$PKI/server.crt" >/dev/null
}

issue_server_certificate() {
    if server_certificate_is_fresh; then
        return
    fi
    extensions=$(mktemp)
    printf '%s\n' "subjectAltName=$SERVER_NAMES" "basicConstraints=CA:FALSE" \
        "keyUsage=critical,digitalSignature,keyEncipherment" \
        "extendedKeyUsage=serverAuth" >"$extensions"
    openssl req -quiet -newkey rsa:2048 -nodes -keyout "$PKI/server.key.new" \
        -out /tmp/server.csr -subj "/CN=localhost"
    openssl x509 -req -in /tmp/server.csr -CA "$PKI/ca.crt" -CAkey "$PKI/ca.key" \
        -CAcreateserial -CAserial "$PKI/ca.srl" -days "$SERVER_DAYS" \
        -extfile "$extensions" -out "$PKI/server.crt.new"
    rm -f "$extensions" /tmp/server.csr
    # A reload of nginx between the two moves would see a mismatched pair; nginx
    # then keeps the old pair and takes the new one at the next reload.
    mv "$PKI/server.key.new" "$PKI/server.key"
    mv "$PKI/server.crt.new" "$PKI/server.crt"
    echo "certs: server certificate issued, $(openssl x509 -enddate -noout -in "$PKI/server.crt")"
}

make_authority
issue_server_certificate
if [ "${1:-}" = "--watch" ]; then
    while :; do
        sleep "$CHECK_EVERY_S"
        issue_server_certificate
    done
fi
