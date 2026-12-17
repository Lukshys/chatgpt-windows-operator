![From chat to your apps. An original illustration of ChatGPT controlling a selected Windows app.](docs/operator-banner.svg)

# ChatGPT Windows Operator

**Open, see, and control the Windows apps you approve from a regular ChatGPT conversation.**

**[↓ Download RC3 for Windows](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/windows-operator-v0.1.0rc3-win-x64.zip)** · [Verify SHA-256](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/SHA256SUMS.txt) · [Release notes](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3)

[![RC3 pre-release](https://img.shields.io/badge/RC3-pre--release-2563eb?style=flat-square)](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3)
[![Windows 11 x64](https://img.shields.io/badge/Windows-11_x64-32476e?style=flat-square)](docs/INSTALL.md#before-you-start)
[![MIT licence](https://img.shields.io/badge/licence-MIT-52627b?style=flat-square)](LICENSE)

**Use ordinary ChatGPT Instant.** RC3’s Paint demonstration ran in regular ChatGPT web with Instant. Select your paired plugin with `@` in a conversation where its tools are available. Codex and Work mode are optional for this workflow. Normal ChatGPT limits and tool availability apply. [Verified Paint demonstration](#verified-paint-demonstration)

## Get started

1. **Install on Windows.** Use Windows 11 x64 build 26100 or later and 64-bit Python 3.15 with the `py` launcher and Tk. Match the ZIP’s SHA-256 to the published checksum, extract it, and run **Install.cmd** as your normal Windows user. [Installation and checksum guide](docs/INSTALL.md)
2. **Pair once in ChatGPT web.** In Windows Setup, select the pinned Secure MCP Tunnel companion, enter your private tunnel details, and choose **Pair ChatGPT**. Keep the runtime key in Setup. In ChatGPT web on that PC, add the owner-only plugin using **Tunnel** and **OAuth**, then approve the pairing prompt on Windows. [Connection guide and OAuth settings](docs/CONNECT.md)
3. **Choose what to trust.** Select an installed app and save its **Vision**, **Mouse**, and **Keyboard** permissions. Choose **Trust selected app** and set an expiry for recurring access, or use an attended approval for a one-off session. [Choose app permissions](docs/CONNECT.md#3-approve-applications)
4. **Ask ChatGPT.** Keep Windows unlocked and Setup connected. In a new regular ChatGPT conversation, select the private plugin with `@` and ask for standing approval for a trusted app. ChatGPT may ask for its own tool confirmation in the conversation. [Start a conversation](docs/CONNECT.md#4-use-windows-operator-in-chatgpt)

## Verified Paint demonstration

![Illustration of the verified results. Paint shows the red swatch selected and, after reconnecting, a selection border around the blank canvas.](docs/paint-demo-illustration.svg)

*Original illustration of the observed results.*

In regular ChatGPT Instant, Operator opened Paint, selected the red swatch with the mouse, and verified it in a fresh window capture. After the tunnel and worker restarted, a new conversation reused the same signed grant without another Windows prompt. ChatGPT pressed Ctrl+A and verified the selection border on the blank canvas. [RC3 acceptance results](docs/VALIDATION.md#rc3-results)

> Use Windows Operator with standing approval to open Paint on a blank canvas. Select the red swatch and verify it in a fresh capture. Leave the canvas blank, save nothing, and release the session.

## What RC3 can do

- **Find and open apps.** Windows Setup discovers compatible installed apps. ChatGPT can launch and focus the ones you enable.
- **See and verify changes.** Capture the selected window or a smaller region and check the result after an action.
- **Use mouse and keyboard.** Click, right-click, double-click, scroll, drag, type text, or use supported keys and shortcuts such as Tab, Enter, and Ctrl+A.
- **Return to an app later.** A locally signed standing grant binds the exact app, its allowed actions, the paired connection, and an expiry. It survives an ordinary reconnect.

### RC2 to RC3

| | RC2 | RC3 |
| --- | --- | --- |
| Approval | One Windows approval per app session | Signed trust for recurring sessions, plus attended approval |
| Window and input | Full-window capture, click, scroll, and keyboard | Adds region capture, right-click, double-click, drag, and more editing shortcuts |
| Stop | Ends current or pending control | Emergency stop stays latched across restarts until local restore |

### More app examples

- **Spotify.** Search for a track you name, start playback, and confirm the player state. App discovery was observed. Playback is an unverified RC3 example.
- **Firefox.** Use a blank tab, enter `example.com` in the address bar, and read the page heading. App discovery was observed. Browsing is an unverified RC3 example.
- **Notepad and VLC.** RC1 verified typing into a blank Notepad document. RC2 verified opening VLC’s empty playlist. [Earlier release evidence](docs/VALIDATION.md#earlier-release-evidence)

## How the connection works

![ChatGPT connects through Secure MCP Tunnel to Windows Operator, which controls the authorised apps.](docs/operator-flow.svg)

Setup starts with every app disabled. The tunnel uses an outbound connection, and each lease covers one approved app. Physical input can take over. Use **Revoke app trust** to end recurring access or **Emergency stop** to block control until you restore it locally. [Permissions and security](docs/SECURITY.md)

Pair through ChatGPT web on the Windows PC. On mobile, use the same connection if your client and workspace expose the private plugin’s tools. RC3 acceptance used desktop web. [Desktop and mobile access](docs/CONNECT.md#mobile-and-away-from-pc-use) · [Optional local Codex setup](docs/CODEX.md)

## Known limits and troubleshooting

- Compatibility varies by app, build, and how the app launches. File Explorer, elevated windows, and remote software installation are outside RC3’s scope. [Compatibility](docs/VALIDATION.md)
- In two longer RC3 runs, `release` returned `native_session_denied` and the following status check showed no active lease. A separate release check succeeded. If you see that denial, check `status` before trying more input. [Troubleshooting](docs/CONNECT.md#troubleshoot)

## Support the project

Windows Operator is free and open source. Give the project a star, report a bug with a synthetic example, or contribute a fix or compatibility note. Donations are optional. [GitHub issues](https://github.com/Lukshys/chatgpt-windows-operator/issues) · [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

[Security reporting](SECURITY.md) · [Third-party notices](THIRD-PARTY.md) · [Previous releases](https://github.com/Lukshys/chatgpt-windows-operator/releases)
