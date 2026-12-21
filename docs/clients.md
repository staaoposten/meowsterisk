# Phones and Telegram

[Meowsterisk](../README.md) · [Bot commands](#bot-commands) · [Server administration](operations.md)

## Account settings

Send `/register TOKEN` in a private chat with the bot. Administrators can use [the admin menu](#admin-menu) without an invitation. Save the password when it appears. Use `/mine` to retrieve your extensions and server settings later.

| SIP client field | Value |
| --- | --- |
| Server or domain | Host from `/mine` |
| Port and transport | Values from `/mine`, normally TLS on TCP 5061 |
| Username and authentication ID | Four-digit extension |
| Password | SIP password from registration or reset |
| Media encryption | Required SRTP with SDES |
| Audio codecs | G.722 and G.711 (PCMU or PCMA) |
| DTMF | RFC 4733 |


## Calls and messages

| Number | Service |
| --- | --- |
| `600` | Echo. Speak, listen and press `#` to finish. |
| `601` | Audio playback |
| `602` | Keypad test. Enter digits and press `#` for playback. |
| `1000–1999` | Conference rooms |
| `2000–8999` | Member extensions |
| `9000–9099` | Funny sounds. Open **Numbers → Funny sounds** to see installed clips and durations, then dial one from your SIP phone. |
| `9100–9999` | Reserved |

Dial an extension to ring all registered devices. For text messages, send a SIP MESSAGE to the same number.

Use `/room 4` for a four-person conference. Share the number and six-digit PIN privately. Each member can have one active room. The defaults are 60 minutes and 12 participants.

## Bot commands

Send `/start` in a private chat. Members and configured administrators get a chat keyboard. Guests see only the invitation reminder until they register.

- **My account** shows your Telegram ID, server and number count, with buttons for devices, history, phone tests and conferences.
- **Numbers** lists your extensions and opens the directory and search.
- **Online** shows visible members with active registrations. Tap **Refresh** to check again.
- **Settings** controls directory visibility, missed-call alerts, language and password resets.
- **Help** includes setup and calling guides, diagnostics and the command list.

| Member command | Action |
| --- | --- |
| `/start`, `/menu` | Show the greeting or return to the main keyboard |
| `/account`, `/settings` | Show your profile or preferences |
| `/help`, `/guide`, `/calls`, `/commands` | Open help, phone setup, calling instructions or the command list |
| `/lang en`, `/lang ru` | Select English or Russian |
| `/register TOKEN [PASSWORD]` | Redeem an invitation |
| `/mine [PAGE]`, `/devices [PAGE]` | Show account settings or registered devices |
| `/reset NUMBER [PASSWORD]` | Change the password and clear all device registrations |
| `/book [PAGE]`, `/find QUERY` | Browse the directory or search by name or number |
| `/sounds [PAGE]` | List available recordings by dial number |
| `/online [PAGE]` | List members with active registrations |
| `/hide on`, `/hide off` | Hide or show your directory entry |
| `/history [PAGE]` | View your calls from the last seven days |
| `/notify on`, `/notify off` | Enable or disable missed-call alerts |
| `/room [CAPACITY]` | Create a room or retrieve the current one |
| `/test` | Check registration and recent echo traffic |

With open registration, use `/register` or `/register - PASSWORD`. Custom passwords require 12–64 characters without spaces.

## Admin menu

Send `/menu` in a private chat from an account listed in `ADMIN_TELEGRAM_IDS` and tap **Numbers**.

1. Select **Add my number** to register yourself, or **Assign number** and enter the recipient's numeric Telegram ID. If you don't know their ID, use **Create invite**.
2. Type a free extension from **2000–8999** or tap **Pick a free number**.
3. Check the recipient and tap **Confirm**. Save the SIP password. For assignments, the bot shows it to the administrator, who should share it privately with the recipient.

Repeat to add more numbers without replacing existing ones. **Cancel** or `/cancel` abandons the current prompt. After a bot restart, open `/menu` again. **Numbers** lists your extensions. **All numbers** lists extensions and owners. Use **Manage access** to revoke a number or block or unblock a member.

| Administrator command | Action |
| --- | --- |
| `/register [NUMBER] [PASSWORD]` | Add a personal extension without an invitation. Omit the number for a random one or use `/register - PASSWORD` |
| `/invite` | Create a single-use invitation valid for 24 hours |
| `/assign ID [NUMBER]` | Assign a new or additional extension |
| `/revoke NUMBER` | Remove one extension |
| `/block ID` | Remove the member’s extensions and room, then block registration |
| `/unblock ID` | Allow registration again without restoring extensions |
| `/accounts [PAGE]` | List extensions and owners |
| `/status` | Check Asterisk connectivity and the extension count |

## Client compatibility

Linphone CLI 5.3.105 and baresip 1.1.0 passed local TLS and SRTP echo tests on Linux. Tests also covered SIP messaging and simultaneous ringing on three devices. MicroSIP on Windows and physical mobile devices remain unverified.

- **Android** — Allow background data and foreground service notifications. Test incoming calls with the screen off and after switching from Wi-Fi to mobile data.
- **iOS** — Background ringing is unreliable without [VoIP push](https://developer.apple.com/documentation/pushkit/responding-to-voip-notifications-from-pushkit). Meowsterisk includes no push gateway. [Flexisip](https://www.linphone.org/en/flexisip-sip-server/) requires a compatible client and push credentials.
