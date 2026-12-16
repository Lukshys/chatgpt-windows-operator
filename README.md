# Windows Operator

Give ChatGPT eyes and hands on your Windows PC. Windows Operator connects a regular ChatGPT web conversation to Windows applications you approve. It can launch a supported app, focus a window, capture its interface, use mouse and keyboard input, and capture the result for verification.

**Regular ChatGPT** is the main experience and uses a private, owner-managed MCP connection. **Codex** can use the same tools through a local stdio server on the Windows PC. The preview starts with the Microsoft Store versions of **Calculator** and **Notepad**.

## Install

Use Windows 11 x64 build 26100 or later, 64-bit Python 3.15 with Tk, and a standard user session. Download the installer ZIP and checksum from [GitHub Releases](https://github.com/Lukshys/windows-operator/releases), verify the ZIP with `Get-FileHash -Algorithm SHA256`, extract it, and run **Install.cmd**. Setup installs the exact verified Python wheels in a per-user environment. It opens a setup window where you can choose apps and permissions.

![Windows Operator Setup with blank connection fields and app permissions](docs/setup-preview.png)

**Try Calculator first.** Enable Calculator, Window vision, Pointer and Keyboard in Setup, save permissions, and click **Test Calculator**. Approve the visible Windows application prompt. Verify `56` in Calculator after the diagnostic. For a normal connected test, use the steps in the [regular ChatGPT guide](docs/CONNECT.md).

## Connect regular ChatGPT

Use ChatGPT web with access to custom MCP plugins, your own OpenAI Secure MCP Tunnel, and the official Windows tunnel client. The setup window lets you start the private connection when you are at the PC. Follow the [regular ChatGPT guide](docs/CONNECT.md) for authentication, workspace eligibility, discovery and the first controlled task.

> Discover and open Notepad. Verify the new document is blank, type `Windows Operator verification 2468`, capture the window again, and release the session. Report the line after reading it from the image.

![Real Notepad window after accepting keyboard input through the ordinary ChatGPT tools](docs/notepad-live.png)

For a second workflow, open Calculator and calculate `7 × 8` using its window and keyboard. Use a disposable window with no personal content. Approval covers the selected app, so review what the open windows contain before approving.

## Connect Codex

[Local Codex setup](docs/CODEX.md) registers the same application tools on the PC. This connection is useful alongside the separately configured software-development tools in Codex. Operator's tools cover supported apps and have no general shell or filesystem command interface.

## Permissions and stop

Choose the app and categories in local Setup. Each session still needs visible Windows approval and expires. The backend binds to verified window identity, checks focus before input, and rejects old mouse coordinates. Read the [security model](docs/SECURITY.md) before enabling access. Physical keyboard or mouse input can take over. The `stop` tool, closing the private connection, and disabling permissions provide other ways to revoke access.

An expired frame requires a fresh capture and new coordinates. After a failed write, observe the app before repeating input. Windows controls foreground activation and may prevent input while a secure desktop, different window, or privileged application is active. The [diagnostics and maintenance guide](docs/INSTALL.md) covers setup failures, repair, upgrade, rollback and uninstall.

## Preview status

See [validation and limitations](docs/VALIDATION.md) for the tested Windows and ChatGPT paths. Mobile use, Spotify, unattended operation, software installation through chat, elevated UI and additional app profiles remain outside this preview. A future phone workflow could reuse the same authenticated connection where the ChatGPT client supports it. No phone playback claim is made without an observed test.

## Contribute

Keep patches scoped to app control, consent, setup or recovery. Reproduce with synthetic text and a disposable app window. Attach redacted outcomes and identify the Windows build and client surface, rather than posting live logs or screenshots with personal data. Report security issues through GitHub's private vulnerability reporting if enabled. See the [security policy](SECURITY.md) for what to include.

MIT licensed and attributed to **Lukshys**. See [licence](LICENSE), [third-party notices](THIRD-PARTY.md) and [release checks](docs/RELEASE.md).
