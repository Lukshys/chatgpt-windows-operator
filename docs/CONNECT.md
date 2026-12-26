# Connect regular ChatGPT

Use a private connection for one owner and one Windows PC. First pair on the PC, then choose which apps and folders can be accessed from later ChatGPT conversations. Before pairing, confirm your ChatGPT web workspace shows **Add custom MCP server** under **Plugins → Add**. Custom MCP access depends on the workspace and your role. [OpenAI’s availability and setup guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## 1. Prepare an owner-only connection

1. Open [Platform Tunnels](https://platform.openai.com/settings/organization/tunnels). Use a private Secure MCP Tunnel associated with the ChatGPT workspace you intend to use. Your runtime key and ChatGPT operator need **Tunnels Read + Use**. Creating a tunnel also requires **Manage**. [Tunnel permissions and workspace association](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels#permissions-and-access)
2. Download the official Windows x64 **tunnel-client v0.0.21**, verify its archive checksum, and extract it. Setup checks the selected `tunnel-client.exe` against that pinned build. Keep one running client for the private tunnel. [Official companion download](https://github.com/openai/tunnel-client/releases/tag/v0.0.21)
3. Open Windows Operator Setup. Use **Browse** to select the verified executable, enter the **Tunnel ID** and restricted **Runtime key**, and confirm that the connection is private. Optionally select **Save connection in Windows Credential Manager** to reuse the details after restarting Setup. Enter the runtime key only in Windows Setup. Use the tunnel ID in the ChatGPT form. A separate login to OpenAI Platform may be needed to manage the tunnel and runtime key.

## 2. Pair the Windows PC and ChatGPT

1. Select **Pair ChatGPT** in Windows Setup. Wait for **Ready for one local ChatGPT pairing** and keep Setup open.
2. On that PC, open [ChatGPT Plugins](https://chatgpt.com/plugins) in your browser. Choose **Add → Add custom MCP server**, name it **Windows Operator**, select **Tunnel**, and choose the same private tunnel.
3. Select **OAuth** and use the discovered **Dynamic Client Registration** in **Advanced OAuth settings**. Leave `operator:control` enabled and add `offline_access` under **Base scopes** so the link can renew its short-lived credential.
4. Review the notice, create the plugin for your account and select **Connect**. Approve **Windows Operator – pair ChatGPT** on Windows. Keep the plugin private. This prompt pairs the connection. App permissions are configured in the next step.

Pairing lasts up to 30 days. If you stopped the connection, select **Start private connection** in Windows Setup and use the same linked plugin. To pair again after expiry or revocation, stop any existing connection with **Disconnect**, then select **Pair ChatGPT**. To remove access, select **Forget saved connection** in Windows Setup and disconnect the named plugin from ChatGPT.

## 3. Approve applications

1. Search the installed app list in Setup. Select the app and review its exact package or executable identity. Use **Refresh installed apps** to rescan after installing software.
2. Enable **Allow selected app**, select **Vision**, **Mouse** and **Keyboard** as needed, and click **Save app permissions**. Mouse control also requires Vision.
3. For recurring access, select **Trust selected app** and choose an expiry from 1 to 30 days. The signature covers only this app, these permissions and the paired ChatGPT connection. Use **Revoke app trust** whenever you want to end that access.

Saved app permissions also support attended sessions. When ChatGPT requests attended approval, Windows asks once for that lease. Choose standing approval in your request to use an existing trust grant. Changes to the saved app permissions or its executable identity can require a fresh trust grant. [Security and permissions](SECURITY.md)

### Approve folders separately

After pairing, choose **Folder permissions…** in Setup. Select a local folder, give it an alias, choose operations and an expiry, then select **Trust folder**. In ChatGPT, use that alias. The folder tools use paths relative to it. [Folder setup and supported actions](FOLDERS.md)

## 4. Use Windows Operator in ChatGPT

Keep Setup open and its private connection running, with Windows signed in and unlocked. Open a regular ChatGPT conversation and select your Windows Operator plugin with `@`. RC3’s Paint workflow used Instant in the web client. Your account, workspace, and model determine tool availability and usage limits.

### First-run Paint check

In Setup, enable Paint with **Vision** and **Mouse** and save its app permissions. Start with a blank canvas.

> Open my approved Paint app with one-session approval. Select a colour from the toolbar, verify the selected colour in a fresh capture, and release control. Leave the canvas blank and save nothing.

Approve the Windows prompt for that app session when it appears. You should see Paint on the PC and get a fresh capture showing the selected swatch. A separate ChatGPT tool confirmation may appear in the conversation. If you created a valid grant with **Trust selected app**, ask for **standing approval** instead to reuse it without another Windows app prompt.

For precise requests, ask ChatGPT to discover the app, acquire it, launch or bind its window, and verify the result in a fresh capture. At the end, ask it to release the lease and check that `status` reports `active: false`. [Examples and validation](../README.md#verified-paint-demonstration)

### Inspect and click a control

For an attended session with Vision, ask for `inspect_controls` on the bound window after capture. Use the frame returned by that inspection. A new capture requires a new inspection before a control click. A mouse-enabled session can use `click_control` when the inspection returns a click point in that same frame. The worker checks the control and its point again before clicking. Capture a new frame to verify the result before continuing.

### Work with an editor and its dialogs

For a blank editor, enable **Vision**, **Keyboard** and **Read focused text**. Request attended approval. Use `type_text` for Unicode or `type_keyboard` for printable ASCII supported by the active keyboard layout. The keyboard path checks the whole string before typing. If focus or the layout changes, input can stop partway through. Check the result before trying again.

`read_focused_text` reads the focused editable field in the bound foreground window. Check `truncated` before comparing the result. The limit is 512 UTF-16 units and password, read-only, hidden and unsupported fields are refused. **Read focused text** and **Owned dialogs** are separate opt-ins for attended sessions and both require Vision.

With **Owned dialogs** enabled, `list_windows` may include a modal dialog with an `owner_window_id`. Check the owner, bind the listed dialog and use its own fresh capture. If the dialog closes, list windows again and bind the owner. A dialog in a different process, a nested dialog or one without a verified disabled owner stays outside this workflow.

### Work across trusted apps

Use **Trust selected app** for each app you want in the workflow. After acquiring the first app with standing approval, ChatGPT can call `switch_app` with its current ticket and the destination from `discover_apps`. The switch uses the destination’s own grant and issues a fresh ticket. Ask ChatGPT to find or launch the destination, bind its window, and get a new capture before using the mouse. The previous app stays open, and ChatGPT can switch back while its trust grant remains valid.

If the returned window is minimized or the capture is unavailable, stop sending input. Check the window locally, restore it if needed, and start a fresh session if physical input ended the previous one. Bind and capture again before clicking.

## Mobile and away-from-PC use

Pair on the Windows PC through ChatGPT web. Once paired, regular ChatGPT web can reach the approved app through the private tunnel while the PC remains unlocked and Setup is connected.

OpenAI documents custom MCP setup on web. On mobile, use the same linked private plugin if your ChatGPT client and workspace expose its tools. If it is missing or an action is unavailable, use ChatGPT web. RC3, RC5 and RC6 used desktop web for hosted acceptance. RC4’s folder tests used authenticated local MCP. RC6 has no separate phone acceptance result. [OpenAI’s availability guidance](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## Troubleshoot

| What you see | What to do |
| --- | --- |
| **Add custom MCP server** is missing | OpenAI lists full custom MCP support on ChatGPT web for Business and Enterprise/Edu, subject to role and workspace permissions. Check that your workspace allows private custom plugins. [Current availability](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt#availability-and-requirements) |
| **Folder tools are missing after an update** | Confirm RC6 is running and the ChatGPT plugin is connected. Refresh its tool list if your workspace offers that option. If you replace the plugin, pair it locally and reapprove the desired grants. |
| **OpenAI rejected the tunnel credential** | Check the runtime key’s expiry and Tunnels Read + Use permissions, the tunnel ID and the workspace association. Stop the connection before entering updated details. |
| Pairing or tool discovery fails | Keep Setup open, wait for the paired connection to report ready, and confirm you selected the same private tunnel in ChatGPT. Make sure only one companion client is running for it. |
| ChatGPT still shows an old tool list | Restart the installed connection and refresh the plugin’s tool list where available. A new conversation can help after the tool list has refreshed. |
| Windows asks for consent again | Ask for standing approval. Check that you used **Trust selected app**, that its grant and pairing remain valid, and that the correct plugin is selected. A ChatGPT tool confirmation is separate from the Windows prompt. |
| App, window or focus is denied | Unlock Windows, clear unexpected dialogs, and check the approved app identity and permissions. Use a compatible direct executable entry if a launcher opens the app in a different process. |
| Frame or session is stale | Ask for a fresh capture if the lease is active. If it has ended, start a fresh bounded task. Verify the app’s state before repeating any action. |
| `release` returns `native_session_denied` | Check `status`. If it reports `active: false`, there is no active lease to release. If it reports an active lease or you need control stopped immediately, use **Emergency stop** in Setup or the `stop` tool. |

In two longer RC3 workflows, `release` returned `native_session_denied` and the following `status` calls showed inactive leases. The cause was not established. A separate standing acquire-and-release check succeeded and also confirmed inactivity. [Acceptance details](VALIDATION.md#rc3-results)

## Attended-only connection

For a fresh unpaired install, you can choose **Start private connection** instead of **Pair ChatGPT**. Add the owner-only tunnel as a private custom MCP server in ChatGPT web. If your workspace permits this attended transport, select **No authentication** for the upstream MCP setting. Secure MCP Tunnel and workspace access controls still apply. Use this mode only with an owner-only tunnel. Every app lease requires local Windows consent. [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
