# ChatGPT Windows Operator

**Ask ChatGPT to open an app, work with a file or check what changed on your Windows PC. You choose the apps, folders and actions it can use.**

[![Animated demo showing ChatGPT finding a trip clue in File Explorer and searching for Kyoto in a browser](docs/operator-demo.gif)](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc6/operator-demo.mp4)

*An illustrated example. ChatGPT reads a clue from a trusted folder, closes Explorer and uses a separately approved browser to look up the destination.* [Watch the 15-second video](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc6/operator-demo.mp4)

**[↓ Download RC6 for Windows](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc6/windows-operator-v0.1.0rc6-win-x64.zip)** · [Verify SHA-256](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc6/SHA256SUMS.txt) · [Release notes](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc6)

[![RC6 pre-release](https://img.shields.io/badge/RC6-pre--release-2563eb?style=flat-square)](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc6)
[![Windows 11 x64](https://img.shields.io/badge/Windows-11_x64-32476e?style=flat-square)](docs/INSTALL.md#before-you-start)
[![MIT licence](https://img.shields.io/badge/licence-MIT-52627b?style=flat-square)](LICENSE)

[Compare versions and choose by task](docs/VERSIONS.md)

## What’s new in RC6?

| Task | What changes |
| --- | --- |
| **Type into an editor** | Choose keyboard-layout input for printable ASCII, or keep using Unicode text. Use Ctrl+Z to undo in apps that support it. |
| **Check what arrived** | With attended approval and **Read focused text**, ask for the focused editor’s value. Password and read-only fields are excluded. |
| **Handle a dialog** | Enable **Owned dialogs** for an attended session. Check the owner, bind the dialog and use a fresh capture of that window. |
| **Return to a minimized app** | Operator waits for Windows to restore the approved window and verifies focus before capture. |

[Editor and dialog setup](docs/CONNECT.md#work-with-an-editor-and-its-dialogs) · [Switch apps](docs/CONNECT.md#work-across-trusted-apps) · [Test results](docs/VALIDATION.md#rc6-results)

**Verified in regular ChatGPT Instant.** A test editor accepted a note, returned the exact text and opened an owned confirmation dialog. A separate native test restored a minimized viewer after switching apps. [Test details and limitations](docs/VALIDATION.md#rc6-results)

**Already using RC5?** Your existing grants keep their scope. Choose the new attended permissions in Setup only for apps that need them. Refresh the plugin’s tool list after updating.

## Use regular ChatGPT

If you reach a Codex usage limit, you can still use your paired Operator plugin when ChatGPT Instant and its connected tools are available. Open regular ChatGPT web, select the plugin with `@`, and ask it to use an app or folder you’ve approved. ChatGPT’s account, model and tool limits still apply, and availability can change. [First-run Paint check](docs/CONNECT.md#first-run-paint-check)

- **Instant** is the regular ChatGPT option used in the RC3 Paint test.
- **Codex** is a coding client. Its optional local Operator setup uses Windows approval for each app session. [Local Codex setup](docs/CODEX.md)
- **Work** is a separate ChatGPT mode. The workflow on this page runs in a regular ChatGPT conversation.

## Get started

**Check before you download.** In the ChatGPT web workspace you want to use, open **Plugins** and look for **Add custom MCP server** under **Add**. Hosted control requires that permission and access to your own Secure MCP Tunnel. The Windows installer requires Windows 11 x64 build 26100 or later and 64-bit Python 3.15 with the `py` command and Tcl/Tk. [Check your workspace and Windows setup](docs/INSTALL.md#before-you-start)

1. **Install.** Download the RC6 ZIP and its checksum file. Verify the ZIP, extract it, then run **Install.cmd** inside the extracted `windows-operator` folder as your normal Windows user. Choose **Install, update, or repair**. [Installation and checksum guide](docs/INSTALL.md)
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

## More prompts to try

- **Check a note.** “In my approved blank editor, use attended approval to type ‘Weekend plan’ with keyboard-layout input. Read the focused field and verify the exact text. Release control.”

Use disposable examples and ask ChatGPT to release control when it finishes.

- **Mystery trip.** “Open my approved Trips folder, navigate to Mystery weekend and read clue.txt. Close Explorer, then use my approved browser to look up the destination in a blank tab. Show me the result and release control.”
- **Two trusted apps.** “Open my trusted viewer, check the selection, then switch to my trusted editor and type a short note in the blank document. Switch back, verify the selection and release control.”
- **Attended control check.** “Use attended approval to open my test app. Inspect the controls, click the Select button if it has a verified click point, then show me what changed.”

The trip and browser examples illustrate possible workflows. Browser compatibility depends on the app and build.

- **Spotify.** “Open my approved Spotify app, search for the track I name, and tell me when the player shows it’s playing.”
- **Firefox.** “Open my approved Firefox window, enter `example.com` in a blank tab, and tell me the heading you see.”
- **An approved test folder.** “List the files in `examples`. Open that folder in File Explorer, navigate to `notes`, verify the listing, then close the Explorer window.”
- **Any compatible app you approve.** “Open my authorised app, show me the window, and scroll down one step. Capture it again and tell me what changed.”

For earlier verified examples, RC1 typed into a blank Notepad document and RC2 checked VLC’s empty playlist. [Earlier release evidence](docs/VALIDATION.md#earlier-release-evidence)

## How the connection works

![ChatGPT connects through Secure MCP Tunnel to Windows Operator, which checks separately authorised apps and folders.](docs/operator-connection.svg)

Setup starts with zero enabled apps and no folder grants. The tunnel uses an outbound connection. Each app session covers one approved app. File tools check a separate grant for the selected folder and operation. [Permissions and security](docs/SECURITY.md)

Pair through ChatGPT web on the Windows PC. On mobile, use the same connection if your client and workspace expose the private plugin’s tools. The hosted Paint test used desktop web. Phone support depends on the tools exposed by your client. [Desktop and mobile access](docs/CONNECT.md#mobile-and-away-from-pc-use) · [Optional local Codex setup](docs/CODEX.md)

## If something doesn’t work

- **The plugin is missing or offline.** Check the selected ChatGPT workspace, Setup’s connection status, and the tunnel’s key and permissions. [Connection troubleshooting](docs/CONNECT.md#troubleshoot)
- **An app asks for Windows approval.** Check that its grant is still valid and that you asked for standing approval on the paired connection.
- **A folder is missing.** Check its alias, expiry, and selected actions. After re-pairing, issue a new folder grant. If you changed location or added a tab in the managed Explorer window, close it locally and open a fresh one. [Folder permissions](docs/FOLDERS.md)
- **Release is denied.** In two longer RC3 runs, `release` returned `native_session_denied` and `status` showed no active lease. A separate release check succeeded. Check `status` before trying more input.

Compatibility varies by app, build, and launcher. Folder tools require ordinary folders on a fixed local drive. Remote deletion, linked paths, cross-grant moves, elevated windows, arbitrary shell commands, and remote software installation are outside RC6’s scope. [File limits](docs/FOLDERS.md#work-with-files-directly) · [Compatibility results](docs/VALIDATION.md)

## Support the project

**Trying RC6? Tell us what worked or where it failed.** Share your Windows build, app version, whether it’s a Store or desktop install, and the action you tried. Use a blank or synthetic example when reporting a bug. [Report a bug or compatibility result](https://github.com/Lukshys/chatgpt-windows-operator/issues)

Windows Operator is free and open source. Stars, contributions, and optional donations are welcome. [Ko-fi](https://ko-fi.com/lukshys) · [Buy Me a Coffee](https://buymeacoffee.com/lukshys)

[Security reporting](SECURITY.md) · [Third-party notices](THIRD-PARTY.md) · [Previous releases](https://github.com/Lukshys/chatgpt-windows-operator/releases)
