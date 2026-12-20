# Connecting a phone

Start a private chat with the bot, send `/register TOKEN` and save the password in a password manager. Use the four-digit number as both the SIP user and authentication user. Enter the host and port shown by `/mine`. Use the host name that appears on the certificate. For a private CA or self-signed certificate, verify its fingerprint through a separate trusted channel and install it on the phone if supported. Keep certificate verification enabled.

Choose TLS, mandatory SRTP with SDES key exchange, G.722 and PCMU or PCMA. Use RFC 4733 for DTMF. Use UDP and plain RTP only if the operator has selected UDP compatibility mode. Send SIP MESSAGE to the recipient's four-digit address for basic text messaging. Group chat, file transfers and delivery receipts are outside this service.

## Client checks

On Linux loopback, Linphone CLI 5.3.105 and baresip 1.1.0 registered over TLS and completed SRTP echo calls with test audio. Linphone also sent a SIP message and called an extension registered on three baresip instances. All three rang and one answered. The message arrived on one contact. Physical-device results and MicroSIP testing are pending.

The bundled self-signed generator uses a P-256 server certificate. The tested Linphone build rejected an earlier self-signed RSA certificate with CA privileges. Verify both the hostname and the trust chain when troubleshooting a handshake.

| Client | Setup and checks |
| --- | --- |
| MicroSIP on Windows | Set SIP server and domain, login and username. Select TLS and mandatory SRTP. Check 600, 601, 602 and incoming calls. |
| Linphone | Add a third-party SIP account. Choose the server's transport and SRTP. Check a call in both directions and a text message. |
| baresip | Configure a SIP account with the server and port, TLS transport, authentication password and mandatory SDES. Load the G.711 and SRTP modules. Check registration, echo and DTMF. |

For a free Android setup, try a SIP client that supports a persistent foreground service, such as baresip for Android. Allow its ongoing notification and background data. Check app-specific battery restrictions. Call after 15 and 60 minutes with the display off and repeat after Wi-Fi to cellular handover. Record OS, device, app version, network, power settings and registration count. Vendor power policies may interrupt calls.

Check `/devices` for up to three registrations. Ring all devices, answer one and verify that the others stop. Test outside the server's LAN. On 600, speak and press #, then repeat `/test`. Packet counts describe the PBX side. Listen for actual echo and check both directions with another member.

## Push feasibility

[Apple's PushKit guidance](https://developer.apple.com/documentation/pushkit/responding-to-voip-notifications-from-pushkit) describes how incoming VoIP pushes wake a suspended client. A SIP registration alone cannot guarantee iOS background ringing. Telegram missed-call alerts arrive after a call ends.

[Flexisip in Push Gateway mode](https://www.linphone.org/en/flexisip-sip-server/) could front Asterisk, handle device registrations and route push requests through APNs or Firebase. This needs a compatible app and push credentials or a provider agreement. [Linphone documents the scope of its hosted push support](https://www.linphone.org/en/features/) and [professional external integration](https://www.linphone.org/en/news/release-flexisip-account-manager-2-0/). The stack ships without a push service. Before deploying a gateway, arrange app authorization, test registration refresh after wakeup and verify that forking, cancellation and credential changes propagate to the gateway.
