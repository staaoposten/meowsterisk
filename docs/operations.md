# Server administration

[Meowsterisk](../README.md) · [Phone setup](clients.md) · [Configuration defaults](../.env.example)

## Installation

Run commands from the repository root. The installer supports `apt-get`, `pacman` and `apk` with systemd or OpenRC. It uses root, `sudo` or `doas` to install dependencies and enable Docker.

| Command | Action |
| --- | --- |
| `./setup.sh` | Install and start services. Build locally unless images are already selected. |
| `./setup.sh --prebuilt` | Pull images for the checked-out commit and start services |
| `./setup.sh --configure` | Create `.env` without installing packages or starting services |
| `./setup.sh --check` | Validate `.env` and the Compose configuration |
| `./setup.sh --non-interactive` | Install using environment variables or the existing `.env` |


Registration requires an invitation by default. Set `OPEN_REGISTRATION=yes` to allow anyone who can reach the bot to register.

## Prebuilt images

[GitHub Actions](../.github/workflows/test.yml) publishes both Linux amd64 images to GHCR under the full commit ID and a tag matching the workflow run number, such as `build-42`. The installer pulls by commit ID and checks that both images match the revision and build. If a tag is missing, the installer tries the parent commit only when changes are limited to `README.md` and Markdown files in `docs/`.

For private packages, run `docker login ghcr.io` with a GitHub username and a [classic token with `read:packages`](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-to-the-container-registry). Use the same privileges as Compose, for example `sudo docker login ghcr.io`.

```sh
./setup.sh --prebuilt
```

After verification, the installer saves the full commit ID in `.env.d/images.env`. New builds appear in `docker ps` as `meow-bot:build-42` and `meow-asterisk:build-42`. Older images keep their original names. If you remove the local tags, rerun `./setup.sh --prebuilt` to restore them. Use the Make targets or `scripts/compose` to keep that selection. To resume local builds, move the file aside and run `make up`.

### Actions archive

If publication fails, download the **images** artifact from the trusted `main` run within one day. Extract it to `~/meow-images` on the server. Install Docker and check out the same commit. Back up an existing installation before switching revisions.

```sh
(cd ~/meow-images && sha256sum -c SHA256SUMS) &&
sh ~/meow-images/load-images ~/meow-images/images.tar.gz &&
./setup.sh
```

The loader checks both images against the current commit. Docker may still need to pull PostgreSQL and Certbot. On a prebuilt installation, `--prebuilt` and `make upgrade` contact GHCR.

If GHCR denies a push to an existing package, check [Manage Actions access](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility) for both packages. The repository needs write access.

## Network and media

Set `SIP_HOST` to the domain or IPv4 address phones can reach. Set `BIND_IP` to the server interface address, or `0.0.0.0` for all IPv4 interfaces. For a VPN, use the VPN address and check routing from a client.

| Inbound traffic | Default port | Settings |
| --- | --- | --- |
| SIP over TLS | TCP 5061 | `SIP_MODE=tls`, `SIP_PROTOCOL=tcp`, `SIP_PORT=5061` |
| SIP over UDP, optional | UDP 5060 | `SIP_MODE=udp`, `SIP_PROTOCOL=udp`, `SIP_PORT=5060` |
| SRTP or RTP audio | UDP 10000–10199 | `RTP_START`, `RTP_END` |
| HTTP certificate validation only | TCP 80 | `HTTP_PORT` |

Allow the selected SIP transport and media range through both cloud and host firewalls. Forward the same ports through NAT and disable SIP ALG. Asterisk terminates SRTP. UDP compatibility mode sends unencrypted audio and should stay on a trusted VPN.

Choose an unused Docker subnet for `PRIVATE_NET`. Keep PostgreSQL, AMI (default TCP 5038) and the Docker socket private. The bot uses outbound HTTPS for Telegram long polling.

### Telegram connectivity

The bot health check confirms that database setup finished. The bot retries temporary Telegram startup failures with increasing delays up to one minute and respects longer rate limits from Telegram. Check `scripts/compose logs --tail=30 bot` for retries. Once the host is stable, compare HTTPS access from the host and the bot network without sending your token.

```sh
curl -IsS --max-time 10 https://api.telegram.org/ | head -1
scripts/compose run --rm --no-deps bot python -c 'from http.client import HTTPSConnection; c = HTTPSConnection("api.telegram.org", timeout=10); c.request("HEAD", "/"); print(c.getresponse().status)'
```

An HTTP redirect confirms that the endpoint replied. Run `make doctor` to check the bot credentials and the rest of the stack.

## Certificates

Select `CERT_MODE` during setup. Both ACME modes require a domain and `CERT_EMAIL`.

| Mode | Requirements |
| --- | --- |
| `self` | Default one-year certificate. Distribute the verified public certificate to clients. |
| `existing` | Place `fullchain.pem` and the unencrypted `privkey.pem` in `.env.d/certs/`. |
| `http` | Forward public TCP 80 to `HTTP_PORT`. Certbot needs exclusive use of the host port. |
| `cloudflare` | Set `dns_cloudflare_api_token = TOKEN` in `.env.d/cloudflare.ini` with mode `0600`. Limit DNS edit access to the zone. |

Certbot checks renewal twice daily. Preserve the `acme` volume. Test renewal with `scripts/compose exec certbot certbot renew --dry-run`.

Replace existing PEM files together. Asterisk checks for changes every five minutes. Run `make doctor` after rotation. To regenerate a self-signed pair, back up and move both files, run `make up` and update client trust.

## Daily operations

| Command | Action |
| --- | --- |
| `make up` | Apply configuration changes |
| `make status`, `make logs` | Inspect services or follow logs |
| `make doctor` | Check DNS, TLS, PostgreSQL, PJSIP, AMI, RTP settings and Telegram |
| `make cli` | Open the Asterisk console |
| `make restart`, `make down` | Restart services or stop the stack and retain volumes |
| `git pull --ff-only && make upgrade` | Back up, pull or build the new revision, then run diagnostics |

Set `ROOM_MINUTES` and `ROOM_LIMIT` to change conference duration and capacity.

### Funny sounds

Place licensed mono 8 kHz, 16-bit PCM recordings in `soundpacks/` on the server. Use filenames from `9000.wav` through `9099.wav`. Dial `9000` on your SIP phone to play `9000.wav` once. Hang up to stop playback early.

Optionally add `soundpacks/numbersbot.txt` in UTF-8. Use one title per line, such as `9000 - Cat at the door`. The old phonebook's `[9000]` section headers are ignored. Only installed recordings appear under **Numbers → Funny sounds** or `/sounds` in Telegram.

Compose mounts the same directory read-only in both services. Recreate the bot container on upgrade to pick up the mount. After that, reopen the list to see changes. Keep the directory readable by both services and copy it separately when moving servers. Git, container images and database backups exclude these files.

### Recovery

Run `make backup` to create a dump and print its path. Store it securely off-host with `.env`, certificates, ACME state and local audio. Dumps contain member data and SIP credential digests. They exclude registrations, call history and media counters.

`make restore FILE=.env.d/backups/NAME.dump` creates a rollback dump and **replaces the database**. Use only a trusted archive. Clients must register again. Review revoked accounts before reopening access. If restore fails, keep traffic stopped until the database and settings agree.

## Verification

| Command | Coverage |
| --- | --- |
| `make test` | Installer and TLS diagnostics with uv |
| `make test-integration` | PostgreSQL 17 tests and migration round trip |
| `make test-call` | Member call, history and echo audio |
| `make test-load` | 500 registrations and 30 simultaneous five-second echo calls |

Docker tests use a disposable database. Direct integration tests truncate tables in `TEST_DATABASE_URL`.

Installation and reboot recovery passed on Debian 13, Ubuntu 24.04, Arch Linux and Alpine 3.23 VMs. Load tests ran locally. Telegram tests used a simulator and ACME tests used Pebble.

After deployment, call `600` from another network and run `/test` within ten minutes. RX and TX count packets at Asterisk. For one-way audio, check the advertised media address and UDP forwarding. Confirm audio in both directions with another member, then test missed-call delivery and certificate renewal.
