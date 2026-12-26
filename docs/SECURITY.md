# Permissions and security

Windows Operator runs as your normal Windows user on an unlocked desktop. Setup starts with zero apps enabled. Each lease covers one approved app, and input targets a window selected from that app.

## Choose what ChatGPT can do

| Permission | What it allows |
| --- | --- |
| **Vision** | Capture the selected app window or a rectangular region. Images go to the requesting client, so choose a clean app window. |
| **Mouse** | Move, click, right-click, double-click, scroll or drag within the selected window. This permission requires Vision and a fresh one-use frame for each pointer action. |
| **Keyboard** | Type text or send supported keys and shortcuts to the bound foreground window. App shortcuts can read or write the Windows clipboard through that app. |
| **Read focused text** | Share up to 512 UTF-16 units from the focused editable field. Requires Vision and attended approval. |
| **Owned dialogs** | List and bind eligible modal popups belonging to a verified app window. Requires Vision and attended approval. Mouse and keyboard still require their own permissions. |

**Attended** access asks for one local Windows approval per session. **Standing** access uses a locally signed grant for the selected app, exact permissions, expiry and paired ChatGPT connection. A valid standing grant can be used by later conversations on the same connection. It lasts 1–30 days, subject to the pairing remaining valid. Each lease is shorter, with a default of 180 seconds and a supported range of 60–240 seconds.

An attended vision session can inspect visible accessibility controls in the bound foreground window. This can share control names and automation IDs. Password controls are skipped, and editable values are outside control inspection. Reading a field requires the separate permission above. Both new permissions start disabled and stay unavailable during standing sessions. Clicking a control also requires mouse permission, a fresh frame, and a matching live control and click point.

Switching apps on the paired connection starts a fresh single-app lease. The destination needs its own valid standing grant. The old ticket, bound window and frames expire at handoff. Physical input takeover continues through the switch.

The catalog recognises exact registered package identities and supported Windows GUI executables. Desktop approvals pin the executable’s SHA-256. An app update can therefore require you to review the changed identity and approve it again. A launcher’s permission never extends to its child processes. ChatGPT sees the approved catalog entries. Full executable paths and other discovered apps stay in Setup.

## Sign and revoke standing access

Owner-only Secure MCP Tunnel access protects the transport. Windows Operator separately checks the OAuth credential for the one ChatGPT connection paired at Windows before accepting a standing grant. The private signing key and stored client registration use Windows data protection. The local profile stores token digests. Optional storage of the tunnel details uses Windows Credential Manager.

- **Revoke app trust** ends standing access for the selected app. To remove attended access as well, disable that app and save its permissions.
- **Forget saved connection** revokes the local pairing and removes its saved tunnel details. Disconnect the named plugin in ChatGPT too. A new pairing uses a new binding and needs new trust grants.
- Local audit records cover pairing, trust issuance and revocation, standing leases and emergency stop. These records omit screenshots, input content, session tickets and credentials.

Give standing access only to the app capabilities you want to delegate. A mouse click or keypress can have consequences within an approved app, so review which apps you trust and what is open in them.

## Approve folders separately

An app grant and a folder grant cover different tools. A folder grant signs the root’s Windows identity, selected operations, expiry and paired connection. Folder tools use the alias and relative paths. They reject linked and protected paths and require a separate folder grant even when you already trust the app that usually opens a file. Revoke folder trust in Setup to deny future folder operations. Read operations can send your file names and supported text to the requesting client. [Folder permissions](FOLDERS.md)

## Take over and stop

- Physical keyboard input, a deliberate pointer movement or a click can end the session. Window identity, input focus and pointer position are checked before dispatch. A changed desktop, lock screen or protected window can stop or block the operation.
- **Release** ends the current lease and leaves the app open. Check the reported status when a release fails. [Known release result and recovery](CONNECT.md#troubleshoot)
- **Emergency stop** in Setup or the MCP `stop` tool revokes active and pending control and persists across restarts and repairs. Use **Restore control** in local Windows Setup to allow new leases. Earlier tickets remain invalid. An in-flight Windows call may finish before its next cancellation check, and an open local prompt may need to be dismissed. An Explorer window already visible on your desktop may need to be closed locally.

The private tunnel is opt-in and outbound. The paired worker and diagnostics listen on Windows loopback. Keep lease tickets in tool calls to their issuing worker. Administrative execution, shell commands, caller-supplied launch arguments, protected Windows surfaces and remote software installation are outside the project’s control scope.
