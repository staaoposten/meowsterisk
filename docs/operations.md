# Operating the network

## Network and media

The standard stack has three permanent services. Only Asterisk publishes SIP and RTP. PostgreSQL uses a separate internal bridge. AMI accepts the monitor login on that bridge with no privileged actions. The bot initiates HTTPS connections to Telegram. Never expose the database, AMI or Docker socket to clients.

| Traffic | Default | Configuration |
| --- | --- | --- |
| SIP TLS with SDES SRTP | TCP 5061 | `SIP_MODE=tls`, `SIP_PROTOCOL=tcp`, `SIP_PORT=5061` |
| SIP compatibility mode with clear audio | UDP 5060 | `SIP_MODE=udp`, `SIP_PROTOCOL=udp`, `SIP_PORT=5060` |
| Media | UDP 10000–10199 | `RTP_START` and `RTP_END` |
| HTTP validation only | TCP 80 | `HTTP_PORT` |

Choose one SIP mode for the network. Restrict UDP compatibility to a trusted VPN. The PBX terminates media encryption. Forward the same signaling and media ports to the Docker host. Size the media range for an RTP and RTCP pair per call leg and allow for simultaneous ringing. Disable SIP ALG. Set `BIND_IP` to a host interface or 0.0.0.0, `SIP_HOST` to the client-facing domain or IPv4, and `PRIVATE_NET` to an unused Docker subnet. Use an A record that resolves to the reachable address. For a VPN, check DNS and routing from inside the VPN. `AMI_PORT` defaults to 5038 inside the stack.

Asterisk anchors audio, rewrites NAT contacts and uses symmetric RTP, rport and keepalives. Presence counts unexpired registrations. A phone that just lost connectivity may remain visible until its registration expires. Registration does not prove that the phone can receive audio.

## Certificates

Select `CERT_MODE` during installation. Keep the same host when renewing.

- `self` creates a one-year certificate once. Check its expiration and distribute the verified public certificate. To replace it, back up and move both PEM files out of the directory, run `make up` and redistribute trust.
- `existing` uses the PEM pair supplied by the operator. Replace both files together and check `make doctor` after five minutes.
- `http` requires `CERT_EMAIL` and public TCP port 80 forwarded to `HTTP_PORT`. The standalone validator needs exclusive access.
- `cloudflare` requires `CERT_EMAIL` and a private `.env.d/cloudflare.ini` with `dns_cloudflare_api_token = TOKEN` and mode 0600. Limit DNS edit access to the relevant zone. DNS validation publishes no HTTP port.

Both ACME modes use the certificates profile and retain Certbot state in the acme volume. Certbot checks renewal twice a day. The PBX checks for a replacement chain every five minutes and reloads the transport. Verify the served certificate after rotation. Test renewal with `scripts/compose exec certbot certbot renew --dry-run`. Do not delete the volume during upgrade.

## Daily operations

| Command | Use |
| --- | --- |
| `make setup`, `make up` | Install or build and start a configured deployment |
| `make status`, `make logs`, `make cli` | Check services, follow logs or enter the PBX console |
| `make doctor` | Validate settings, SIP transport, ODBC, RTP settings, DNS, AMI, TLS and Telegram |
| `make restart`, `make down` | Restart processes or remove containers while retaining volumes |
| `make backup` | Write a restricted PostgreSQL custom archive under `.env.d/backups/` |
| `make restore FILE=path.dump` | Stop traffic, save a rollback dump, replace the database from a trusted archive and restart |
| `make upgrade` | Back up, pull images, rebuild the checked-out revision and run diagnostics |

Use `make up` to apply edited settings. After a reboot, check `make status`, `make doctor` and a real echo call. If AMI fails, verify the private subnet and the monitor secret. For one-way audio, check port forwarding, the advertised address and packet counts in `/test`. The diagnostic report expires in ten minutes. Keep verbose logs and traces private.

One active room per member lasts `ROOM_MINUTES` minutes (default 60). `ROOM_LIMIT` is the maximum capacity (default 12). Call the returned room number and enter the six-digit PIN. Optional files such as `soundpacks/9000.wav` should be readable by the PBX, mono 8 kHz 16-bit PCM. Only install recordings you have permission to use.

### Recovery

Copy the database archive off-host securely. Keep a separate protected copy of `.env`, the certificate and ACME state, and any local audio. Dumps contain credential digests and member data. They exclude contacts, call history and diagnostic media counters. Restored clients must re-register. Restoring an old dump can reinstate revoked credentials, so review accounts before exposing the service. When moving hosts, restore settings and certificates first, build both images, then restore the archive. If restore fails, leave traffic stopped until the database and settings are consistent.

## Verification

- `make test` runs installer tests using uv. The unattended test uses simulated package and service commands.
- `make test-integration` runs pytest and the migration round trip against disposable PostgreSQL 17 in Docker.
- `make test-call` registers two accounts and checks a member call, its history entry and a media echo through SIPp.
- `make test-load` registers 500 accounts and places 30 simultaneous five-second echo calls. Each call must exceed 50 received and transmitted packets at the PBX.

Local baseline on Linux with PostgreSQL 17.5, Asterisk 22.12.0 and SIPp 3.8.0 included 500 registered members and 30 simultaneous UDP echo calls. A separate pair of SIPp endpoints completed a member call. A live baresip registration rejected the old password after reset, accepted its replacement and rejected that replacement after revocation. A local conference admitted two callers, rejected an incorrect PIN, enforced the two-member limit and closed at expiry. These tests used directly installed binaries. They do not establish deployment reliability or WAN capacity.

Docker tests use a separate Compose project and a temporary database. Direct execution of integration tests truncates tables in `TEST_DATABASE_URL`. Only point it at a disposable test instance.

Before release, record ten clean installations and repeat setup and reboot tests on Debian, Ubuntu, Arch and Alpine. Verify bidirectional external calls, three-device ringing and cancellation, reset and revocation with live clients, conference PIN rejection, room limits and expiry, SIP text delivery, Telegram alerts and retention. Exercise ACME renewal and recovery on a clean host. Complete the [device checks](clients.md) with screen-off and network handover tests. A loopback load result establishes a baseline for that machine only.
