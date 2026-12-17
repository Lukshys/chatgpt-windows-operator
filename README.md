# ChatGPT Windows Operator

**Give regular ChatGPT eyes and hands on the Windows applications you approve.**

[Download RC3](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3) · [Connect ChatGPT](docs/CONNECT.md) · [Use Codex locally](docs/CODEX.md) · [Security](docs/SECURITY.md)

> **RC3 is a single-owner developer preview for Windows 11 x64.** Pair a private ChatGPT connection, then choose which apps can use recurring access. Each trusted app permission has an expiry and can be revoked from Windows Setup.

Windows Operator can find a supported installed application, open it, focus a window, read its interface, and interact with it using mouse and keyboard. A fresh window image lets ChatGPT check whether the action worked. Use attended approval for a single session or signed standing access for a trusted app.

## From a conversation to a Windows window

```mermaid
flowchart LR
    Chat[Regular ChatGPT] --> Tunnel[Private Secure MCP Tunnel]
    Tunnel --> Operator[Windows Operator]
    Owner[Local pairing, app permissions and stop] --> Operator
    Operator --> App[Authorised app window]
    App -->|Fresh window image| Operator
```

Setup reads the Windows application catalog and shows compatible packaged and desktop applications. Search for the app you want, pick its **Vision**, **Mouse** and **Keyboard** permissions, and save. Use **Refresh installed apps** after installing new software. ChatGPT sees the apps you authorised locally. [Permission model](docs/SECURITY.md)

## Get started

1. Use Windows 11 x64 build 26100 or later and 64-bit Python 3.15 with Tk. Download the ZIP, verify it with `Get-FileHash -Algorithm SHA256`, extract it, and run **Install.cmd** as your normal Windows user. [Release downloads](https://github.com/Lukshys/chatgpt-windows-operator/releases)
2. In Setup, select an installed app and save its permissions. For a first run, use a blank document or another window containing test data. [Install, update and uninstall](docs/INSTALL.md)
3. Set up your own private Secure MCP Tunnel and pair regular ChatGPT web once from your Windows PC. Availability depends on your account and workspace. [ChatGPT connection guide](docs/CONNECT.md)
4. Try the Paint example below. Use an attended session or select **Trust selected app** in Setup for recurring control. Physical takeover, the `stop` tool and ending the connection can revoke active control. [Troubleshooting](docs/CONNECT.md#troubleshoot)

![Windows Operator Setup with a searchable application catalog and separate permissions](docs/setup-preview.png)

### Try an ordinary ChatGPT request

> Open my approved Paint app on a blank canvas. Select a colour from the toolbar, take a fresh window image to verify the selection, then release the session. Leave the canvas untouched.

You can also try typing a short line into a blank Notepad document and asking ChatGPT to read it back from the new image. [See the verified Notepad result](docs/notepad-live.png) · [Validation and compatibility](docs/VALIDATION.md)

Regular ChatGPT opened an isolated VLC window, selected its playlist control, verified the empty playlist in a new capture, and released the session in RC2 acceptance. [Acceptance results](docs/VALIDATION.md)

### Use Codex locally

Codex can use the same Windows application tools over local stdio. Regular ChatGPT uses the private hosted connection. [Codex setup](docs/CODEX.md)

### Mobile and away-from-PC use

Trusted apps are available from the paired connection while Windows is unlocked and Operator is running. Mobile availability depends on ChatGPT client and workspace support. RC3 validation used regular ChatGPT web. [Mobile and away-from-PC status](docs/CONNECT.md#mobile-and-away-from-pc-use)

## Preview compatibility

| App type | What to expect |
| --- | --- |
| Registered packaged apps | Windows starts the exact package and app you approved. Paint and Notepad are examples. |
| Desktop GUI apps | Setup discovers supported direct shortcuts. If an update changes the approved executable, review it again. |
| Separate launchers and helpers | Each window needs a supported identity of its own. A launcher's permission never extends to its child processes. |
| File Explorer | Planned as a separately approved folder session. Explorer remains disabled in the general app catalog because its process also hosts shared Windows shell surfaces. |

Elevated or protected windows fall outside the supported scope. Rendering and focus behaviour vary across apps. [Compatibility and limitations](docs/VALIDATION.md)

## Support the project

If Windows Operator helps you, give the repository a star, report a bug with a synthetic reproduction, or contribute a fix or compatibility note. Donation links are optional. Windows Operator remains free and open source. [GitHub issues](https://github.com/Lukshys/chatgpt-windows-operator/issues) · [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

Please keep personal information and live logs out of issue reports. [Security reporting](SECURITY.md) · [MIT licence](LICENSE) · [Third-party notices](THIRD-PARTY.md)
