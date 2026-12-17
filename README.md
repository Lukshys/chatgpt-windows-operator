# ChatGPT Windows Operator

**Control your Windows apps from a regular ChatGPT conversation.**

Ask ChatGPT to open an app you approve, see its window, and use the mouse or keyboard. For apps you trust, approve access once in Windows Setup and use them again in future conversations.

[Download the Windows installer](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/windows-operator-v0.1.0rc3-win-x64.zip) · [SHA-256 checksums](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/SHA256SUMS.txt) · [RC3 release notes](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3)

**RC3 pre-release** · Windows 11 x64 build 26100 or later · One owner, one paired ChatGPT connection

## What RC3 can do

| Capability | What you can ask ChatGPT to do |
| --- | --- |
| Find and open apps | Discover approved apps from your Windows app catalog, launch one, and select its window. Refresh the catalog after installing software. |
| See and verify | Read a fresh screenshot of the selected window or a smaller region, then check what changed after an action. |
| Use mouse and keyboard | Click, right-click, double-click, scroll or drag within the approved window. Type text and use supported keys and shortcuts such as Tab, Enter and Ctrl+A. |
| Return in another conversation | Use a locally signed standing grant tied to the exact app, allowed actions, paired connection and expiry. The grant survives an ordinary reconnect. |

Windows Setup starts with every app disabled. You choose **Vision**, **Mouse** and **Keyboard** per app. Physical input can take over, and **Emergency stop** blocks new sessions across restarts until you restore control locally. [Permissions and security](docs/SECURITY.md)

## Get started

1. **Install.** Get 64-bit Python 3.15 with its `py` launcher and Tk. Verify the ZIP against `SHA256SUMS.txt`, extract it, then run **Install.cmd** as your normal Windows user. [Installer and checksum instructions](docs/INSTALL.md)
2. **Connect regular ChatGPT.** In Windows Setup, enter the details of your own private Secure MCP Tunnel and select **Pair ChatGPT**. Add the private plugin in ChatGPT web on that PC and approve the one-time Windows pairing prompt. [Connect ChatGPT step by step](docs/CONNECT.md)
3. **Approve an app once.** Select an app, save the permissions you want, then choose **Trust selected app** and set an expiry. For a one-off task, leave standing access off and approve one attended session instead. [Choose app permissions](docs/CONNECT.md#3-approve-applications)
4. **Use it in ChatGPT.** Open a new conversation and select the private plugin with `@`. Ask it to use standing approval for a trusted app and verify the result. Keep Setup running, the private connection active, and Windows unlocked. [Start a conversation](docs/CONNECT.md#4-use-windows-operator-in-chatgpt)

## Try it in ChatGPT

Start with a blank Paint document. In the RC3 test, regular ChatGPT selected the red swatch, verified it in a fresh capture, and used the same grant after reconnecting to select the blank canvas with Ctrl+A. Both actions used standing approval. [RC3 acceptance results](docs/VALIDATION.md#rc3-results)

> Use Windows Operator with standing approval to open Paint on a blank canvas. Select the red swatch and verify the selection in a fresh image. Leave the canvas untouched, save nothing, and release the session.

| App | Example request | Evidence |
| --- | --- | --- |
| Spotify | “Open Spotify, search for the track I name, play it, and verify that the player shows it playing. Leave playback running and release control.” | Discovered in the catalog. Playback is an unverified RC3 example. |
| Firefox | “Open Firefox in a blank tab. Click the address bar, type `example.com`, press Enter, and tell me the page heading you see.” | Discovered in the catalog. Browsing is an unverified RC3 example. |
| Notepad | “Open a blank document, type ‘Operator check’, and verify the text in a fresh image. Leave it unsaved.” | [Text entry was demonstrated in RC1.](docs/notepad-live.png) |
| VLC | “Open VLC, show the playlist, and verify that it’s empty before releasing control.” | The playlist workflow was demonstrated in RC2. |

Compatibility varies by app, build and how the app launches. File Explorer, elevated windows and remote software installation are outside RC3’s scope. [Compatibility and earlier results](docs/VALIDATION.md)

## Desktop and mobile ChatGPT

Set up and pair in ChatGPT web on the Windows PC. After pairing, use the same linked plugin in regular ChatGPT web while the PC is unlocked and connected. On a phone, availability depends on whether the mobile client exposes that private plugin and its tools in your account and workspace. RC3 acceptance used desktop web. [Mobile and away-from-PC use](docs/CONNECT.md#mobile-and-away-from-pc-use)

Local Codex is also available through stdio for attended use. [Codex setup](docs/CODEX.md)

## Stop, revoke or troubleshoot

- Use **Revoke app trust** to end recurring access for one app. Use **Forget saved connection** to revoke the pairing.
- Use **Emergency stop** in Setup to stop Operator immediately. Use **Restore control** on Windows to allow new sessions after a stop.
- In two longer RC3 runs, `release` returned `native_session_denied` and a follow-up `status` showed no active lease. A separate release check succeeded. If this happens, check `status` before trying more input. [Troubleshooting](docs/CONNECT.md#troubleshoot)

## Support the project

Windows Operator is free and open source. You can help by starring the repository, filing a bug with a synthetic example, or contributing a fix or compatibility note. Donations are optional. [GitHub issues](https://github.com/Lukshys/chatgpt-windows-operator/issues) · [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

[Security reporting](SECURITY.md) · [MIT licence](LICENSE) · [Third-party notices](THIRD-PARTY.md) · [Previous releases](https://github.com/Lukshys/chatgpt-windows-operator/releases)
