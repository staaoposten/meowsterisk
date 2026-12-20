#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
mode=${1:-guided}
case "$mode" in
    guided|--check|--non-interactive|--configure) ;;
    *) echo "Usage: $0 [--check|--configure|--non-interactive]" >&2; exit 2 ;;
esac

have() { command -v "$1" >/dev/null 2>&1; }
as_root() {
    if [ "$(id -u)" = 0 ]; then "$@"
    elif have sudo; then sudo "$@"
    elif have doas; then doas "$@"
    else echo "Need root, sudo or doas" >&2; exit 1
    fi
}
dependencies() {
    if ! have openssl || ! have make || ! docker compose version >/dev/null 2>&1; then
        if have apt-get; then
            as_root apt-get update
            compose=docker-compose-v2
            if apt-cache show docker-compose-plugin >/dev/null 2>&1; then
                as_root apt-get install -y docker-ce docker-compose-plugin openssl make
            else
                if ! apt-cache show "$compose" >/dev/null 2>&1; then compose=docker-compose; fi
                as_root apt-get install -y docker.io "$compose" openssl make
            fi
        elif have pacman; then
            as_root pacman -S --needed --noconfirm docker docker-compose openssl make
        elif have apk; then
            as_root apk add docker docker-cli-compose openssl make
        else
            echo "Install Docker with Compose v2, OpenSSL and make" >&2; exit 1
        fi
    fi
    if have systemctl && [ -d /run/systemd/system ]; then
        as_root systemctl enable --now docker
    elif have rc-service; then
        as_root rc-update add docker default
        as_root rc-service docker status >/dev/null || as_root rc-service docker start
    fi
    scripts/compose version
}
prompt() {
    printf '%s [%s]: ' "$1" "$2" >&2
    read -r answer
    printf '%s' "${answer:-$2}"
}
configure() {
    if [ -f .env ]; then
        echo "Keeping existing .env. Edit it directly to change settings."
        return
    fi
    SIP_MODE=${SIP_MODE:-tls}
    CERT_MODE=${CERT_MODE:-self}
    if [ "$mode" != --non-interactive ]; then
        SIP_HOST=$(prompt 'SIP domain or IPv4' "${SIP_HOST:-}")
        ADMIN_TELEGRAM_IDS=$(prompt 'Telegram administrator IDs' "${ADMIN_TELEGRAM_IDS:-}")
        if [ -z "${BOT_TOKEN:-}" ]; then BOT_TOKEN=$(prompt 'Telegram bot token' ''); fi
        SIP_MODE=$(prompt 'Transport (tls or insecure udp)' "$SIP_MODE")
        if [ "$SIP_MODE" = tls ]; then
            CERT_MODE=$(prompt 'Certificate (self, existing, http, cloudflare)' "$CERT_MODE")
            case "$CERT_MODE" in
                http|cloudflare) CERT_EMAIL=$(prompt 'ACME email' "${CERT_EMAIL:-}") ;;
            esac
        fi
    fi
    if [ "$SIP_MODE" = udp ]; then SIP_PORT=${SIP_PORT:-5060}; SIP_PROTOCOL=udp
    else SIP_PROTOCOL=tcp; fi
    export SIP_HOST ADMIN_TELEGRAM_IDS BOT_TOKEN SIP_MODE SIP_PORT SIP_PROTOCOL CERT_MODE CERT_EMAIL
    tmp=$(mktemp .env.d/config.XXXXXXXX)
    trap 'rm -f "$tmp"' EXIT
    awk -F= '!/PASSWORD=|SECRET=/ {print $1 "=" (ENVIRON[$1]!="" ? ENVIRON[$1] : $2)}' .env.example >"$tmp"
    for key in POSTGRES_PASSWORD PBX_PASSWORD AMI_SECRET; do
        printf '%s=%s\n' "$key" "$(openssl rand -hex 24)" >>"$tmp"
    done
    awk -f scripts/validate.awk .env.example "$tmp"
    mv "$tmp" .env
}
if [ "$mode" != --check ]; then
    if [ "$mode" != --configure ]; then dependencies; fi
    configure
fi
awk -f scripts/validate.awk .env.example .env
if [ "$mode" = --configure ]; then exit; fi
scripts/compose config -q
if [ "$mode" = --check ]; then exit; fi
scripts/certificates
scripts/compose up -d --wait --build
scripts/doctor
