# Meowsterisk

Run a private, invite-only SIP community with Asterisk 22, PostgreSQL 17 and a bilingual Telegram bot. Only internal numbers are routed. There is no PSTN access or emergency calling.

Asterisk looks up members and contacts through PJSIP Realtime over ODBC. The Python 3.13 bot uses aiogram long polling and SQLAlchemy with asyncpg. It applies Alembic migrations before the PBX starts. Registrations and credential changes need no configuration file edits or AMI reloads.

## Deploy

Use a dedicated Linux machine with a reachable domain or IPv4 address. For a private VPN, advertise the VPN address and restrict the published ports to that interface. Prepare a Telegram bot token and the numeric Telegram IDs of trusted administrators.

For an x86-64 VPS, use a Git checkout of a published `main` commit. Wait for **Test and publish** to succeed on GitHub, then run the following in the checkout. This also works after a failed local build and keeps the existing `.env`.

```sh
git pull --ff-only
./setup.sh --prebuilt
```

The installer pulls both images for the checked-out commit. Private packages require `docker login ghcr.io` with a GitHub username and a classic token with `read:packages`. Use the same Docker account that runs Compose. See [image access and upgrades](docs/operations.md#prebuilt-images).

For a local source build, run `./setup.sh` in a fresh checkout. Asterisk compiles one job at a time by default to limit peak memory.

Press Enter to accept a default in brackets, such as `[tls]`. Enter one numeric Telegram user ID (`123456789`) or several separated by commas without spaces (`123456789,987654321`). Paste the bot token and press Enter. The terminal stays blank while you type or paste it.

The installer detects apt-get, pacman or apk and systemd or OpenRC. It uses root, sudo or doas for system work. Install Docker with Compose v2 first if your distribution lacks a current Compose package. Keep Docker enabled at boot.

- Run `./setup.sh --configure` to create a private `.env` without starting containers. Run `./setup.sh --check` to validate it and the Compose model.
- For unattended installation, export `SIP_HOST`, `ADMIN_TELEGRAM_IDS` and `BOT_TOKEN` through your secret manager. Set other options from [.env.example](.env.example) as needed. Run `./setup.sh --non-interactive`.
- First setup generates three independent secrets. Repeated setup keeps your file and database. Edit `.env` directly for changes. Use plain, unquoted values. Keep permissions at 0600. Avoid exporting conflicting Compose variables. Changing a database password in the file alone will not rotate it in PostgreSQL.
- With existing certificates, put the full chain and unencrypted private key in `.env.d/certs/fullchain.pem` and `.env.d/certs/privkey.pem` and select `existing`. For self-signed TLS, distribute the verified certificate to each client. See [operations](docs/operations.md) for ACME, ports and backup instructions.

## First call

1. Open a private chat with the bot. Send `/start` and choose `/lang en` or `/lang ru`. An administrator can issue a single-use `/invite` valid for 24 hours or use `/assign TELEGRAM_ID [NUMBER]`.
2. Send `/register TOKEN`. Save the generated password. For open registration set `OPEN_REGISTRATION=yes` and use `/register`. A custom password can follow the token, or use `/register - PASSWORD` in open mode.
3. Configure a [SIP client](docs/clients.md) with the returned number, password, host and transport. Send `/test`, call 600 and press # after speaking. Repeat `/test` for the latest media report.
4. Call another member. Up to three registered devices ring together. Use basic SIP MESSAGE to send text to a member.

| Number | Service |
| --- | --- |
| 600, 601, 602 | Echo, playback, DTMF readback |
| 1000–1999 | Temporary PIN-protected conference rooms |
| 2000–8999 | Member extensions |
| 9000–9099 | Optional local audio |
| 9100–9999 | Reserved |

## Bot commands

| Command | Effect |
| --- | --- |
| `/mine`, `/devices` | Show numbers, connection settings and current registrations |
| `/reset NUMBER [PASSWORD]` | Replace your password and clear contacts. Reconfigure all devices. |
| `/book`, `/find QUERY`, `/online` | Browse visible members, search names or numbers and see registered device counts |
| `/hide on`, `/hide off` | Hide or show your profile in the directory |
| `/history`, `/notify on`, `/notify off` | View your last seven days of calls and control missed-call alerts |
| `/room [CAPACITY]` | Create or retrieve your current room. Share its number and PIN privately. |
| `/accounts`, `/status` | Administrators can list assignments and check AMI and the account count |
| `/assign ID [NUMBER]`, `/revoke NUMBER` | Administrators can allocate additional numbers or revoke an extension |
| `/block ID`, `/unblock ID` | Remove all assignments and prevent registration, or allow registration again |

Append a page number to `/book`, `/devices`, `/online`, `/history` or `/accounts`. Use a unique random password whenever possible. Custom passwords use 12–64 printable non-space ASCII characters. The database stores a SIP digest. Treat it as sensitive. The bot only returns a password when assigning or resetting it. The message remains in Telegram until deleted. Administrators who assign a number receive its initial secret. The owner should promptly reset it.

See [operations and verification](docs/operations.md) for release checks. Licensed under [GPLv3](LICENSE).
