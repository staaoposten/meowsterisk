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

## Prebuilt images

GitHub Actions tests pushes and pull requests. After a successful push to `main`, the publish job uploads the two tested Linux amd64 images to `ghcr.io/staaoposten/meowsterisk-bot` and `ghcr.io/staaoposten/meowsterisk-asterisk`. Each tag is the full Git commit ID. The workflow uses GitHub's built-in token and has no access to the VPS.

GitHub defaults new packages to private. The owner can [manage package visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility). For private images, use [Docker login with a classic token](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-to-the-container-registry) with `read:packages` and access to both packages. If the installer uses `sudo` for Docker, use `sudo docker login ghcr.io` as well. Keep registry credentials out of the application's `.env`.

Run `./setup.sh --prebuilt` from the Git checkout with a current Docker Compose v2 plugin. The installer records the selected revision in `.env.d/images.env` after the pull succeeds. Use `make up` to reuse it. To upgrade a running installation after publication, run `git pull --ff-only && make upgrade`. This backs up the database before fetching the new images. A failed pull keeps the previous selection and stops the upgrade. A missing tag usually means the workflow is still running or that the commit was never published.

Use the Make targets or `scripts/compose` so that Compose loads the selected images. To switch back to local builds, move `.env.d/images.env` aside and run `make up`.

### If GHCR denies a push

The test job saves an **images** artifact before publishing. Download it from the trusted `main` run within one day, extract it to `~/meow-images` on the server and use a Git checkout at that run's commit. For an existing installation, run `make backup` before changing revisions. With Docker available, run these commands from the checkout.

```sh
(cd ~/meow-images && sha256sum -c SHA256SUMS) &&
sh ~/meow-images/load-images ~/meow-images/images.tar.gz &&
./setup.sh
```

The loader checks both image tags, platform and revision labels before selecting the pair. It tags them locally under the names Compose expects. Plain `./setup.sh` uses that selection. The `--prebuilt` option and `make upgrade` contact GHCR. PostgreSQL and optional Certbot images still need to be available to Docker.

The publish job pushes only the Linux amd64 manifest. The archive retains the full image index. If a package already exists, check **Package settings → Manage Actions access** and grant the workflow repository write access. [GitHub documents the package-level permissions](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility). A private package can stay private.

## Daily operations

| Command | Use |
| --- | --- |
| `make setup`, `make up` | Install or start a configured deployment using the selected images |
| `make status`, `make logs`, `make cli` | Check services, follow logs or enter the PBX console |
| `make doctor` | Validate settings, SIP transport, ODBC, RTP settings, DNS, AMI, TLS and Telegram |
| `make restart`, `make down` | Restart processes or remove containers while retaining volumes |
| `make backup` | Write a restricted PostgreSQL custom archive under `.env.d/backups/` |
| `make restore FILE=path.dump` | Stop traffic, save a rollback dump, replace the database from a trusted archive and restart |
| `make upgrade` | Back up, pull or build the checked-out revision and run diagnostics |

Use `make up` to apply edited settings. After a reboot, check `make status`, `make doctor` and a real echo call. If AMI fails, verify the private subnet and the monitor secret. For one-way audio, check port forwarding, the advertised address and packet counts in `/test`. The diagnostic report expires in ten minutes. Keep verbose logs and traces private.

One active room per member lasts `ROOM_MINUTES` minutes (default 60). `ROOM_LIMIT` is the maximum capacity (default 12). Call the returned room number and enter the six-digit PIN. Optional files such as `soundpacks/9000.wav` should be readable by the PBX, mono 8 kHz 16-bit PCM. Only install recordings you have permission to use.

### Recovery

Copy the database archive off-host securely. Keep a separate protected copy of `.env`, the certificate and ACME state, and any local audio. Dumps contain credential digests and member data. They exclude contacts, call history and diagnostic media counters. Restored clients must re-register. Restoring an old dump can reinstate revoked credentials, so review accounts before exposing the service. When moving hosts, restore settings and certificates first, pull or build both images, then restore the archive. If restore fails, leave traffic stopped until the database and settings are consistent.

## Verification

- `make test` runs installer and TLS diagnostic tests using uv. The unattended test uses simulated package and service commands.
- `make test-integration` runs pytest and the migration round trip against disposable PostgreSQL 17 in Docker.
- `make test-call` registers two accounts and checks a member call, its history entry and a media echo through SIPp.
- `make test-load` registers 500 accounts and places 30 simultaneous five-second echo calls. Each call must exceed 50 received and transmitted packets at the PBX.

Docker tests use a separate Compose project and a temporary database. Direct execution of integration tests truncates tables in `TEST_DATABASE_URL`. Only point it at a disposable test instance.

### Local verification results

- The Docker suite passed the PostgreSQL 17 migration round trip, an answered member call and 30 simultaneous UDP echo calls with 500 registered accounts. This measures local capacity only.
- Ten consecutive Compose deployments used fresh databases and a local Telegram API simulator. Each passed `make doctor`, invitation and account checks, and repeat configuration with unchanged settings and certificates. A separate recovery drill verified missed-call delivery to the simulator, restored two extensions and confirmed that call history stayed excluded.
- Debian 13, Ubuntu 24.04, Arch Linux and Alpine 3.23 VMs ran the installer and used prebuilt service images. After reboot, all three services became healthy, the TLS transport was available and a saved database record survived. In a separate Compose test, Docker automatically restarted the bot and Asterisk after each process exited. Both became healthy and passed `make doctor`.
- A SIP client in a separate Ubuntu VM called through virtual NAT and Docker's published UDP ports. The client verified 146 matching echo packets on 600, playback audio on 601, DTMF handling on 602 and a generated test tone on 9000.
- Certbot issued and renewed an HTTP-01 certificate against a local Pebble ACME server. In a separate test Asterisk served a replacement certificate without restarting and passed `make doctor`.
- A live baresip registration rejected the old password after reset, accepted its replacement and rejected that replacement after revocation. A local conference admitted two callers, rejected an incorrect PIN, enforced the two-member limit and closed at expiry.

### Checks on your network

Call 600 from outside the Docker network. Check that the SDP connection address points to the client-facing address and the media port falls within the forwarded range. Verify the echo by ear and call a second member on another network to confirm audio in both directions. Check playback on 601, keypad input on 602 and any configured sound packs.

Before release, verify polling and missed-call alerts with a real Telegram bot, exercise the selected certificate challenge with your domain and complete the [device checks](clients.md), including background ringing and network handover.
