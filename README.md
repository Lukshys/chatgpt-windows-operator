![From chat to your apps. An original illustration of ChatGPT controlling a selected Windows app.](docs/operator-banner.svg)

# ChatGPT Windows Operator

**Control approved Windows apps and work with files in approved folders from a regular ChatGPT conversation.**

**[↓ Download RC4 for Windows](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc4/windows-operator-v0.1.0rc4-win-x64.zip)** · [Verify SHA-256](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc4/SHA256SUMS.txt) · [Release notes](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc4)

[![RC4 pre-release](https://img.shields.io/badge/RC4-pre--release-2563eb?style=flat-square)](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc4)
[![Windows 11 x64](https://img.shields.io/badge/Windows-11_x64-32476e?style=flat-square)](docs/INSTALL.md#before-you-start)
[![MIT licence](https://img.shields.io/badge/licence-MIT-52627b?style=flat-square)](LICENSE)

## Out of Codex usage? Keep working through ChatGPT Instant.

If you reach a Codex usage limit, you can continue supported Windows tasks through ChatGPT’s connected tools when Instant and your paired Operator plugin are available. Open regular ChatGPT web, select the plugin with `@`, and ask it to use an app or folder you’ve approved. ChatGPT’s account, model and tool limits still apply, and availability can change. [Verified Paint demonstration](#verified-paint-demonstration)

- **Instant** is the regular ChatGPT option used in the RC3 Paint test.
- **Codex** is a coding client. Its optional local Operator setup uses Windows approval for each app session. [Local Codex setup](docs/CODEX.md)
- **Work** is a separate ChatGPT mode. The workflow on this page runs in a regular ChatGPT conversation.

## Get started

**Check before you download.** In the ChatGPT web workspace you want to use, open **Plugins** and look for **Add custom MCP server** under **Add**. Hosted control requires that permission and access to your own Secure MCP Tunnel. The Windows installer requires Windows 11 x64 build 26100 or later and 64-bit Python 3.15 with the `py` command and Tcl/Tk. [Check your workspace and Windows setup](docs/INSTALL.md#before-you-start)

1. **Install.** Download the RC4 ZIP and its checksum file. Verify the ZIP, extract it, then run **Install.cmd** inside the extracted `windows-operator` folder as your normal Windows user. Choose **Install, update, or repair**. [Installation and checksum guide](docs/INSTALL.md)
2. **Pair ChatGPT.** Prepare your private Secure MCP Tunnel and the official companion client. In Windows Setup choose **Pair ChatGPT**. Once Setup reports it is ready, create a private plugin in ChatGPT web with **Tunnel** and **OAuth**, connect it, and approve the Windows pairing prompt. The runtime key goes in Windows Setup. ChatGPT uses the tunnel ID. [Step-by-step connection guide](docs/CONNECT.md)
3. **Approve one app to start.** In Windows Setup, select Paint, enable **Allow selected app**, choose **Vision** and **Mouse**, and click **Save app permissions**. For repeat use, **Trust selected app** creates a grant with an expiry. Folder access is configured separately under **Folder permissions…**. [App permissions](docs/CONNECT.md#3-approve-applications) · [Folder setup](docs/FOLDERS.md#approve-a-folder)
4. **Try Paint in ChatGPT.** Keep Windows unlocked and Setup connected. Select your plugin with `@` in a new conversation. Ask it to pick a colour on a blank Paint canvas and show you the result. If you chose one-session access, approve the Windows prompt when it appears. ChatGPT may also ask to confirm tool actions. [First-run prompt and expected result](docs/CONNECT.md#first-run-paint-check)

## What can it do?

![Four feature cards for ChatGPT Instant, Windows apps, scoped folders, and standing grants.](docs/operator-capabilities.svg)

- **Find and open apps.** Setup discovers compatible installed apps. ChatGPT can launch, focus, and capture a window from an app you enable.
- **Act and check the result.** Click, scroll, drag, or type in the approved window. Use supported keys and shortcuts, then capture a fresh image to see what changed.
- **Browse and work with files.** Navigate a dedicated File Explorer window within an approved folder. List files or preview a supported text document. Allow separate operations to read, create, edit, copy, move, and rename supported files within the folder tree.
- **Approve once for recurring access.** Signed app and folder grants cover the selected resource, actions, paired connection, and expiry. Revoke either grant locally in Setup.
- **Keep control of your PC.** Take over an app session with physical input. Use emergency stop to block further control until you restore it locally. [Permissions and security](docs/SECURITY.md)

## Verified Paint demonstration

![Illustration of the verified results. Paint shows the red swatch selected and, after reconnecting, a selection border around the blank canvas.](docs/paint-demo-illustration.svg)

*Original illustration of the observed results.*

In regular ChatGPT Instant, Operator opened Paint, selected the red swatch with the mouse, and verified it in a fresh window capture. After the tunnel and worker restarted, a new conversation reused the same signed grant without another Windows prompt. ChatGPT pressed Ctrl+A and verified the selection border on the blank canvas. [RC3 acceptance results](docs/VALIDATION.md#rc3-results)

> Use Windows Operator with standing approval to open Paint on a blank canvas. Select the red swatch and verify it in a fresh capture. Leave the canvas blank, save nothing, and release the session.

## What’s new in RC4?

| Capability | RC3 | RC4 |
| --- | --- | --- |
| App control | App-specific trust, window vision, mouse and keyboard | Same app permissions and controls |
| File Explorer | Outside app control scope | Dedicated Explorer window for an approved folder tree |
| File tools | Outside release scope | Read and create supported files, edit text with SHA-256 checks and backups, copy, move, and rename |
| Local controls | Revocable app grants and persistent emergency stop | Separate expiring folder grants and local file-operation receipts. Emergency stop covers both paths. |

RC3 verified the Paint workflow in regular ChatGPT Instant. RC4 verified its new folder tools through authenticated local MCP against the installed Windows runtime, including a real Explorer window and a disposable folder. [Validation results](docs/VALIDATION.md#rc4-folder-results)

## More prompts to try

These are illustrative workflows. Spotify and Firefox appeared in discovery during earlier testing. Their example actions haven’t been part of release acceptance.

- **Spotify.** “Open my approved Spotify app, search for the track I name, and tell me when the player shows it’s playing.”
- **Firefox.** “Open my approved Firefox window, enter `example.com` in a blank tab, and tell me the heading you see.”
- **An approved test folder.** “List the files in `examples`. Open that folder in File Explorer, navigate to `notes`, verify the listing, then close the Explorer window.”
- **Any compatible app you approve.** “Open my authorised app, show me the window, and scroll down one step. Capture it again and tell me what changed.”

For earlier verified examples, RC1 typed into a blank Notepad document and RC2 checked VLC’s empty playlist. [Earlier release evidence](docs/VALIDATION.md#earlier-release-evidence)

## How the connection works

![ChatGPT connects through Secure MCP Tunnel to Windows Operator, which checks separately authorised apps and folders.](docs/operator-connection.svg)

Setup starts with zero enabled apps and no folder grants. The tunnel uses an outbound connection. Each app session covers one approved app. File tools check a separate grant for the selected folder and operation. [Permissions and security](docs/SECURITY.md)

Pair through ChatGPT web on the Windows PC. On mobile, use the same connection if your client and workspace expose the private plugin’s tools. RC3’s hosted acceptance used desktop web. No separate phone workflow was tested for RC4. [Desktop and mobile access](docs/CONNECT.md#mobile-and-away-from-pc-use) · [Optional local Codex setup](docs/CODEX.md)

## If something doesn’t work

- **The plugin is missing or offline.** Check the selected ChatGPT workspace, Setup’s connection status, and the tunnel’s key and permissions. [Connection troubleshooting](docs/CONNECT.md#troubleshoot)
- **An app asks for Windows approval.** Check that its grant is still valid and that you asked for standing approval on the paired connection.
- **A folder is missing.** Check its alias, expiry, and selected actions. After re-pairing, issue a new folder grant. If you changed location or added a tab in the managed Explorer window, close it locally and open a fresh one. [Folder permissions](docs/FOLDERS.md)
- **Release is denied.** In two longer RC3 runs, `release` returned `native_session_denied` and `status` showed no active lease. A separate release check succeeded. Check `status` before trying more input.

Compatibility varies by app, build, and launcher. Folder tools require ordinary folders on a fixed local drive. Remote deletion, linked paths, cross-grant moves, elevated windows, arbitrary shell commands, and remote software installation are outside RC4’s scope. [File limits](docs/FOLDERS.md#work-with-files-directly) · [Compatibility results](docs/VALIDATION.md)

## Support the project

**Trying RC4? Tell us what worked or where it failed.** Share your Windows build, app version, whether it’s a Store or desktop install, and the action you tried. Use a blank or synthetic example when reporting a bug. [Report a bug or compatibility result](https://github.com/Lukshys/chatgpt-windows-operator/issues)

Windows Operator is free and open source. Stars, contributions, and optional donations are welcome. [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

[Security reporting](SECURITY.md) · [Third-party notices](THIRD-PARTY.md) · [Previous releases](https://github.com/Lukshys/chatgpt-windows-operator/releases)
