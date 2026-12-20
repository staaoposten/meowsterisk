#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
mode=${1:-guided}
case "$mode" in
    guided|--prebuilt|--check|--non-interactive|--configure) ;;
    *) echo "Usage: $0 [--prebuilt|--check|--configure|--non-interactive]" >&2; exit 2 ;;
esac

have() { command -v "$1" >/dev/null 2>&1; }
as_root() {
    if [ "$(id -u)" = 0 ]; then "$@"
    elif have sudo; then sudo "$@"
    elif have doas; then doas "$@"
    else echo "Need root, sudo or doas" >&2; exit 1
    fi
}
install_compose() {
    version=v2.40.3
    name=docker-compose-linux-$(uname -m)
    url=https://github.com/docker/compose/releases/download/$version
    folder=$(mktemp -d)
    trap 'rm -f "$folder/$name" "$folder/checksum"; rmdir "$folder"' EXIT
    (
        cd "$folder"
        curl -fsSLo "$name" "$url/$name"
        curl -fsSLo checksum "$url/$name.sha256"
        sha256sum -c checksum
    )
    as_root install -Dm755 "$folder/$name" /usr/local/lib/docker/cli-plugins/docker-compose
    rm -f "$folder/$name" "$folder/checksum"
    rmdir "$folder"
    trap - EXIT
}
dependencies() {
    if ! have openssl || ! have make || ! docker compose version >/dev/null 2>&1; then
        if have apt-get; then
            as_root apt-get update
            if docker compose version >/dev/null 2>&1; then
                as_root apt-get install -y openssl make
            elif apt-cache show docker-compose-plugin >/dev/null 2>&1; then
                as_root apt-get install -y docker-ce docker-compose-plugin openssl make
            else
                as_root apt-get install -y docker.io openssl make ca-certificates curl
                if apt-cache show docker-compose-v2 >/dev/null 2>&1; then
                    as_root apt-get install -y docker-compose-v2
                elif apt-cache show docker-compose 2>/dev/null | grep -Eq '^Version: ([0-9]+:)?[2-9]\.'; then
                    as_root apt-get install -y docker-compose
                else
                    install_compose
                fi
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
        if [ -x /etc/init.d/cgroups ]; then
            as_root rc-update add cgroups boot
            as_root rc-service cgroups status >/dev/null || as_root rc-service cgroups start
        fi
        as_root rc-update add docker default
        as_root rc-service docker status >/dev/null || as_root rc-service docker start
    fi
    docker compose version
}
prompt() {
    if [ -n "$2" ]; then
        printf '%s [%s]: ' "$1" "$2" >&2
    else
        printf '%s: ' "$1" >&2
    fi
    read -r answer || return 1
    printf '%s' "${answer:-$2}"
}
restore_terminal() {
    stty "$saved_tty"
    printf '\n' >&2
}
read_token() {
    if [ ! -t 0 ]; then
        IFS= read -r BOT_TOKEN
        return
    fi
    saved_tty=$(stty -g)
    trap restore_terminal EXIT
    trap 'exit 1' HUP INT TERM
    stty -echo
    printf 'Telegram bot token (input hidden): ' >&2
    IFS= read -r BOT_TOKEN
    restore_terminal
    trap - EXIT HUP INT TERM
}
configure() {
    if [ -f .env ]; then
        echo "Keeping existing .env. Edit it directly to change settings."
        return
    fi
    SIP_MODE=${SIP_MODE:-tls}
    CERT_MODE=${CERT_MODE:-self}
    if [ "$mode" != --non-interactive ]; then
        echo "Press Enter to accept a default shown in brackets." >&2
        SIP_HOST=$(prompt 'SIP domain or IPv4' "${SIP_HOST:-}")
        ADMIN_TELEGRAM_IDS=$(prompt 'Telegram administrator IDs (e.g. 123456789 or 123456789,987654321)' "${ADMIN_TELEGRAM_IDS:-}")
        if [ -z "${BOT_TOKEN:-}" ]; then read_token; fi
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
    mkdir -p .env.d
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
if [ "$mode" = --check ]; then exec scripts/compose config -q; fi
if [ "$mode" = --prebuilt ]; then scripts/prebuilt; fi
make up
scripts/doctor
