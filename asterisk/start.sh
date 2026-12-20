#!/bin/sh
set -eu
umask 077
cd /etc/asterisk
cat >/etc/odbc.ini <<END
[meow]
Driver=PostgreSQL Unicode
Servername=db
Port=5432
Database=meow
END
cat >res_odbc.conf <<END
[meow]
enabled=yes
dsn=meow
username=pbx
password=$PBX_PASSWORD
pre-connect=yes
max_connections=32
END
cat >manager.conf <<END
[general]
enabled=yes
bindaddr=0.0.0.0
port=$AMI_PORT
[monitor]
secret=$AMI_SECRET
deny=0.0.0.0/0
permit=$PRIVATE_NET
read=none
write=none
END
cat >rtp.conf <<END
[general]
rtpstart=$RTP_START
rtpend=$RTP_END
strictrtp=yes
END
cat >pjsip.conf <<END
[global]
type=global
endpoint_identifier_order=username
default_realm=meowsterisk
keep_alive_interval=30

[transport]
type=transport
protocol=$SIP_MODE
bind=0.0.0.0:$SIP_PORT
local_net=$PRIVATE_NET
external_signaling_address=$SIP_HOST
external_signaling_port=$SIP_PORT
external_media_address=$SIP_HOST
END
# PJSIP also needs to recognize the address on the public-facing Docker bridge.
for ip in $(hostname -i); do
    case "$ip" in
        *:*) continue ;;
        *) printf 'local_net=%s/32\n' "$ip" >>pjsip.conf ;;
    esac
done
if [ "$SIP_MODE" = tls ]; then
    cat >>pjsip.conf <<END
cert_file=/etc/asterisk/fullchain.pem
priv_key_file=/etc/asterisk/privkey.pem
method=tlsv1_2
allow_reload=yes
END
    cp /certs/fullchain.pem /certs/privkey.pem .
    chown asterisk ./*.pem
    (
        while sleep 300; do
            cmp -s /certs/fullchain.pem fullchain.pem && continue
            cp /certs/privkey.pem /certs/fullchain.pem .
            chown asterisk ./*.pem
            asterisk -rx "module reload res_pjsip.so"
        done
    ) &
fi
chown asterisk /etc/odbc.ini ./*.conf
exec asterisk -f -U asterisk -G asterisk
