![From chat to your apps. An original illustration of ChatGPT controlling a selected Windows app.](docs/operator-banner.svg)

# ChatGPT Windows Operator

**Open, see, and control the Windows apps you approve from a regular ChatGPT conversation.**

This checkout includes a separate RC4 folder candidate. The public download below is RC3. [RC4 folder permissions and File Explorer](docs/FOLDERS.md)

**[↓ Download RC3 for Windows](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/windows-operator-v0.1.0rc3-win-x64.zip)** · [Verify SHA-256](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/SHA256SUMS.txt) · [Release notes](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3)

[![RC3 pre-release](https://img.shields.io/badge/RC3-pre--release-2563eb?style=flat-square)](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3)
[![Windows 11 x64](https://img.shields.io/badge/Windows-11_x64-32476e?style=flat-square)](docs/INSTALL.md#before-you-start)
[![MIT licence](https://img.shields.io/badge/licence-MIT-52627b?style=flat-square)](LICENSE)

## Out of Codex usage? Keep working through ChatGPT Instant.

If you reach a Codex usage limit, you can continue supported Windows tasks through ChatGPT’s connected tools when Instant and your paired Operator plugin are available. Open regular ChatGPT web, select the plugin with `@`, and ask it to use an app you’ve approved. ChatGPT’s account, model and tool limits still apply, and availability can change. [Verified Paint demonstration](#verified-paint-demonstration)

- **Instant** is the regular ChatGPT option used in the RC3 Paint test.
- **Codex** is a coding client. Its optional local Operator setup uses Windows approval for each app session. [Local Codex setup](docs/CODEX.md)
- **Work** is a separate ChatGPT mode. The workflow on this page runs in a regular ChatGPT conversation.

## Get started

**You’ll need** Windows 11 x64 build 26100 or later, 64-bit Python 3.15 with the `py` launcher and Tk, and an account or workspace that can add a private custom MCP connection in ChatGPT web.

1. **Install.** Download the RC3 ZIP, check its SHA-256, and extract it. Run **Install.cmd** as your normal Windows user. [Installation and checksum guide](docs/INSTALL.md)
2. **Pair ChatGPT once.** Use the pinned companion and your own private Secure MCP Tunnel. In Setup, choose **Pair ChatGPT**. On that PC, add your owner-only plugin in ChatGPT web using **Tunnel** and **OAuth**, then approve the Windows prompt. Keep the runtime key in Setup. [Connection guide and OAuth settings](docs/CONNECT.md)
3. **Approve an app.** Save its **Vision**, **Mouse**, and **Keyboard** permissions. Select **Trust selected app** with an expiry for repeat use, or choose attended approval for a one-off session. [Choose app permissions](docs/CONNECT.md#3-approve-applications)
4. **Ask in ChatGPT.** Keep Windows unlocked and Setup connected. Select the plugin with `@`, ask for standing approval for a trusted app, and confirm any tool actions ChatGPT presents. [Start a conversation](docs/CONNECT.md#4-use-windows-operator-in-chatgpt)

## What can it do?

![Four feature cards for ChatGPT Instant, Windows control, standing grants, and local safeguards.](docs/operator-feature-cards.svg)

- **Find and open apps.** Setup discovers compatible installed apps. ChatGPT can launch, focus, and capture a window from an app you enable.
- **Act and check the result.** Click, scroll, drag, or type in the approved window. Use supported keys and shortcuts, then capture a fresh image to see what changed.
- **Return to a trusted app.** A standing grant is signed locally and tied to the app, selected permissions, paired connection, and expiry. The grant survives an ordinary reconnect.
- **Keep control of your PC.** Approve each app yourself. Take over with physical input, revoke app trust, or use emergency stop to block control until you restore it locally. [Permissions and security](docs/SECURITY.md)

## Verified Paint demonstration

![Illustration of the verified results. Paint shows the red swatch selected and, after reconnecting, a selection border around the blank canvas.](docs/paint-demo-illustration.svg)

*Original illustration of the observed results.*

In regular ChatGPT Instant, Operator opened Paint, selected the red swatch with the mouse, and verified it in a fresh window capture. After the tunnel and worker restarted, a new conversation reused the same signed grant without another Windows prompt. ChatGPT pressed Ctrl+A and verified the selection border on the blank canvas. [RC3 acceptance results](docs/VALIDATION.md#rc3-results)

> Use Windows Operator with standing approval to open Paint on a blank canvas. Select the red swatch and verify it in a fresh capture. Leave the canvas blank, save nothing, and release the session.

## RC2 to RC3

| | RC2 | RC3 |
| --- | --- | --- |
| Approval | One Windows approval per app session | Signed trust for recurring sessions, plus attended approval |
| Window and input | Full-window capture, click, scroll, and keyboard | Adds region capture, right-click, double-click, drag, and more editing shortcuts |
| Stop | Ends current or pending control | Emergency stop stays latched across restarts until local restore |

## More prompts to try

These are illustrative workflows. Spotify and Firefox appeared in discovery during earlier testing. Their example actions still need RC3 acceptance.

- **Spotify.** “Open my approved Spotify app, search for the track I name, and tell me when the player shows it’s playing.”
- **Firefox.** “Open my approved Firefox window, enter `example.com` in a blank tab, and tell me the heading you see.”
- **Any compatible app you approve.** “Open my authorised app, show me the window, and scroll down one step. Capture it again and tell me what changed.”

For earlier verified examples, RC1 typed into a blank Notepad document and RC2 checked VLC’s empty playlist. [Earlier release evidence](docs/VALIDATION.md#earlier-release-evidence)

## How the connection works

![ChatGPT connects through Secure MCP Tunnel to Windows Operator, which controls the authorised apps.](docs/operator-flow.svg)

Setup starts with every app disabled. The tunnel uses an outbound connection, and each short session covers one approved app. Use **Revoke app trust** at any time to end recurring access. [Permissions and security](docs/SECURITY.md)

Pair through ChatGPT web on the Windows PC. On mobile, use the same connection if your client and workspace expose the private plugin’s tools. RC3 acceptance used desktop web. [Desktop and mobile access](docs/CONNECT.md#mobile-and-away-from-pc-use) · [Optional local Codex setup](docs/CODEX.md)

## If something doesn’t work

- **The plugin is missing or offline.** Check the selected ChatGPT workspace, Setup’s connection status, and the tunnel’s key and permissions. [Connection troubleshooting](docs/CONNECT.md#troubleshoot)
- **An app asks for Windows approval.** Check that its grant is still valid and that you asked for standing approval on the paired connection.
- **Release is denied.** In two longer RC3 runs, `release` returned `native_session_denied` and `status` showed no active lease. A separate release check succeeded. Check `status` before trying more input.

Compatibility varies by app, build, and launcher. File Explorer, elevated windows, and remote software installation are outside RC3’s scope. [Compatibility results](docs/VALIDATION.md)

## Support the project

**Trying RC3? Tell us what worked or where it failed.** Share your Windows build, app version, whether it’s a Store or desktop install, and the action you tried. Use a blank or synthetic example when reporting a bug. [Report a bug or compatibility result](https://github.com/Lukshys/chatgpt-windows-operator/issues)

Windows Operator is free and open source. Stars, contributions, and optional donations are welcome. [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

[Security reporting](SECURITY.md) · [Third-party notices](THIRD-PARTY.md) · [Previous releases](https://github.com/Lukshys/chatgpt-windows-operator/releases)
