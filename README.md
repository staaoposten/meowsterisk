# Meowsterisk

Self-hosted SIP network for private calls, text messages and conferences. Built on Asterisk 22 and PostgreSQL 17, with a Telegram bot for account management in English and Russian.

[Phone setup](docs/clients.md) · [Bot commands](docs/clients.md#bot-commands) · [Server administration](docs/operations.md) · [License](LICENSE)

## Features

- Single-use invitations, open registration or direct assignment
- Up to three devices per extension with simultaneous ringing
- TLS signaling and SRTP audio by default
- Temporary conference rooms with a PIN and participant limit
- Searchable directory, private seven-day call history and optional missed-call alerts

Calls stay within the network. Public telephone numbers and emergency calls are unsupported.

## Installation

Use a Debian, Ubuntu, Arch Linux or Alpine Linux server with a reachable domain or IPv4 address. Prepare a Telegram bot token and the numeric IDs of the administrators.

```sh
git clone https://github.com/staaoposten/meowsterisk.git
cd meowsterisk
```

| Method | Command |
| --- | --- |
| [Prebuilt images](docs/operations.md#prebuilt-images) for Linux x86-64 | `./setup.sh --prebuilt` |
| [GitHub Actions archive](docs/operations.md#actions-archive) for Linux x86-64 | Load the archive, then run `./setup.sh` |
| Local build in a fresh checkout | `./setup.sh` |

Press Enter to accept a default in brackets. Enter administrator IDs as `123456789` or `123456789,987654321`. The installer hides token input and preserves an existing `.env`.

Allow **TCP 5061** and **UDP 10000–10199** for the default configuration. See [network settings](docs/operations.md#network-and-media) for VPNs and custom ports.

## First call

1. An administrator sends `/invite` to the bot and shares the returned `/register TOKEN` command privately.
2. Send the command to the bot within 24 hours. Save your SIP password and [configure your phone](docs/clients.md#account-settings).
3. Dial `600`, speak and press `#`. Send `/test` to the bot to check audio traffic.

## License

[GNU General Public License v3.0](LICENSE)
