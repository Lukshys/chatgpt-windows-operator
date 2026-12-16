# ChatGPT Windows Operator

**Give regular ChatGPT eyes and hands on the Windows applications you approve.**

[Download the Windows installer](https://github.com/Lukshys/chatgpt-windows-operator/releases) · [Connect ChatGPT](docs/CONNECT.md) · [Use Codex locally](docs/CODEX.md) · [Security](docs/SECURITY.md)

> The GitHub download marked `v0.1.0rc1` uses the original Calculator and Notepad catalog. The searchable catalog below is in the `v0.1.0rc2` source candidate. The candidate currently requires attended session approval. Trusted apps and phone use are pending release acceptance.

Windows Operator can find a supported installed application, open it, focus a window, read its interface, and interact with it using mouse and keyboard. A fresh window image lets ChatGPT check whether the action worked. In this candidate you approve each session at the PC. One approval covers multiple scoped actions until the session ends.

## From a conversation to a Windows window

```mermaid
flowchart LR
    Chat[Regular ChatGPT] --> Tunnel[Private Secure MCP Tunnel]
    Tunnel --> Operator[Windows Operator]
    Owner[Local app approval and stop] --> Operator
    Operator --> App[Authorised app window]
    App -->|Fresh window image| Operator
```

Setup reads the Windows application catalog and shows compatible packaged and desktop applications. Search for the app you want, pick its **Vision**, **Mouse** and **Keyboard** permissions, and save. Use **Refresh installed apps** after installing new software. ChatGPT sees the apps you authorised locally. [Permission model](docs/SECURITY.md)

## Get started

1. Use Windows 11 x64 build 26100 or later and 64-bit Python 3.15 with Tk. Download the ZIP, verify it with `Get-FileHash -Algorithm SHA256`, extract it, and run **Install.cmd** as your normal Windows user. [Release downloads](https://github.com/Lukshys/chatgpt-windows-operator/releases)
2. In Setup, select an installed app and save its permissions. For a first run, use a blank document or another window containing test data. [Install, update and uninstall](docs/INSTALL.md)
3. Set up your own private Secure MCP Tunnel and add the private connection in regular ChatGPT web. Availability depends on your account and workspace. [ChatGPT connection guide](docs/CONNECT.md)
4. Ask ChatGPT to use Windows Operator, review the local approval prompt, then check the captured result. Physical keyboard or mouse activity, the `stop` tool, and ending the connection can revoke the session. [Troubleshooting](docs/CONNECT.md#troubleshoot)

![Windows Operator Setup with a searchable application catalog and separate permissions](docs/setup-preview.png)

### Try an ordinary ChatGPT request

> Open my approved Paint app on a blank canvas. Select a colour from the toolbar, take a fresh window image to verify the selection, then release the session. Leave the canvas untouched.

You can also try typing a short line into a blank Notepad document and asking ChatGPT to read it back from the new image. [See the verified Notepad result](docs/notepad-live.png) · [Validation and compatibility](docs/VALIDATION.md)

The candidate also passed an attended third-party test with VLC. Regular ChatGPT opened an isolated VLC window, selected its playlist control, verified the empty playlist in a new capture, and released the session. [Acceptance results](docs/VALIDATION.md)

### Use Codex locally

Codex can use the same Windows application tools over local stdio. Regular ChatGPT uses the private hosted connection. [Codex setup](docs/CODEX.md)

### Mobile and away-from-PC use

Phone-initiated control and recurring trusted-app permissions are unverified. The candidate uses an attended Windows desktop, including for a browser located elsewhere. [Mobile and away-from-PC status](docs/CONNECT.md#mobile-and-away-from-pc-use)

## Preview compatibility

| App type | What to expect |
| --- | --- |
| Registered packaged apps | Windows starts the exact package and app you approved. Paint and Notepad are examples. |
| Desktop GUI apps | Setup discovers supported direct shortcuts. If an update changes the approved executable, review it again. |
| Separate launchers and helpers | Each window needs a supported identity of its own. A launcher's permission never extends to its child processes. |
| File Explorer | Planned as a separately approved folder session. Explorer remains disabled in the general app catalog because its process also hosts shared Windows shell surfaces. |

Elevated or protected windows fall outside the supported scope. Rendering and focus behaviour vary across apps. Mobile and unattended use remain unverified. [Compatibility and limitations](docs/VALIDATION.md)

## Support the project

If Windows Operator helps you, give the repository a star, report a bug with a synthetic reproduction, or contribute a fix or compatibility note. Donation links are optional. Windows Operator remains free and open source. [GitHub issues](https://github.com/Lukshys/chatgpt-windows-operator/issues) · [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

Please keep personal information and live logs out of issue reports. [Security reporting](SECURITY.md) · [MIT licence](LICENSE) · [Third-party notices](THIRD-PARTY.md)
