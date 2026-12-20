# Phones and Telegram

[Meowsterisk](../README.md) · [Bot commands](#bot-commands) · [Server administration](operations.md)

## Account settings

Send `/register TOKEN` in a private chat with the bot. Save the password when it appears. Use `/mine` to retrieve your extensions and server settings later.

| SIP client field | Value |
| --- | --- |
| Server or domain | Host from `/mine` |
| Port and transport | Values from `/mine`, normally TLS on TCP 5061 |
| Username and authentication ID | Four-digit extension |
| Password | SIP password from registration or reset |
| Media encryption | Required SRTP with SDES |
| Audio codecs | G.722 and G.711 (PCMU or PCMA) |
| DTMF | RFC 4733 |

Keep certificate verification enabled. For a self-signed certificate, confirm its fingerprint with the administrator over a separate channel before trusting it. Use UDP and plain RTP only on a trusted network configured for that mode.

## Calls and messages

| Number | Service |
| --- | --- |
| `600` | Echo. Speak, listen and press `#` to finish. |
| `601` | Audio playback |
| `602` | Keypad test. Enter digits and press `#` for playback. |
| `1000–1999` | Conference rooms |
| `2000–8999` | Member extensions |
| `9000–9099` | Optional recordings |
| `9100–9999` | Reserved |

Dial an extension to ring all registered devices. For text messages, send a SIP MESSAGE to the same number.

Use `/room 4` for a four-person conference. Share the number and six-digit PIN privately. Each member can have one active room. The defaults are 60 minutes and 12 participants.

## Bot commands

Brackets mark optional arguments. Replace `ID` with a numeric Telegram user ID and `NUMBER` with a SIP extension.

| Member command | Action |
| --- | --- |
| `/start`, `/help`, `/menu` | Show your Telegram ID and commands |
| `/lang en`, `/lang ru` | Select English or Russian |
| `/register TOKEN [PASSWORD]` | Redeem an invitation |
| `/mine`, `/devices [PAGE]` | Show account settings or registered devices |
| `/reset NUMBER [PASSWORD]` | Change the password and clear all device registrations |
| `/book [PAGE]`, `/find QUERY` | Browse the directory or search by name or number |
| `/online [PAGE]` | List members with active registrations |
| `/hide on`, `/hide off` | Hide or show your directory entry |
| `/history [PAGE]` | View your calls from the last seven days |
| `/notify on`, `/notify off` | Enable or disable missed-call alerts |
| `/room [CAPACITY]` | Create a room or retrieve the current one |
| `/test` | Check registration and recent echo traffic |

With open registration, use `/register` or `/register - PASSWORD`. Custom passwords require 12–64 printable ASCII characters without spaces. Delete password messages after saving them. Update every device after a reset.

| Administrator command | Action |
| --- | --- |
| `/invite` | Create a single-use invitation valid for 24 hours |
| `/assign ID [NUMBER]` | Assign a new or additional extension |
| `/revoke NUMBER` | Remove one extension |
| `/block ID` | Remove the member’s extensions and room, then block registration |
| `/unblock ID` | Allow registration again without restoring extensions |
| `/accounts [PAGE]` | List extensions and owners |
| `/status` | Check Asterisk connectivity and the extension count |

The administrator receives the initial password for a direct assignment. The member should reset it before use.

## Client compatibility

Linphone CLI 5.3.105 and baresip 1.1.0 passed local TLS and SRTP echo tests on Linux. Tests also covered SIP messaging and simultaneous ringing on three devices. MicroSIP on Windows and physical mobile devices remain unverified.

- **Android** — Allow background data and foreground service notifications. Test incoming calls with the screen off and after switching from Wi-Fi to mobile data.
- **iOS** — Background ringing is unreliable without [VoIP push](https://developer.apple.com/documentation/pushkit/responding-to-voip-notifications-from-pushkit). Meowsterisk includes no push gateway. [Flexisip](https://www.linphone.org/en/flexisip-sip-server/) requires a compatible client and push credentials.
