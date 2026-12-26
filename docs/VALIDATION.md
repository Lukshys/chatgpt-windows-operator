# Validation and known limitations

This is a developer preview for standard-user Windows 11 x64. RC3 acceptance used a regular ChatGPT web conversation with GPT-6 Instant, a private Secure MCP Tunnel, and an isolated install from the candidate ZIP.

## RC6 results

The Windows suite passed 47 automated tests. A disposable editor verified keyboard-layout input, undo, bounded readback and exclusion of password and read-only fields. A separate modal dialog was identified by its owner, captured and dismissed before returning to the original editor.

**Regular ChatGPT Instant on the web.** With an isolated installation and a private test connection, ChatGPT used `type_keyboard` to enter a 15-character note and `read_focused_text` to verify the exact value with no truncation. In an attended dialog test it used the current inspected frame to open a confirmation, matched the dialog’s owner to the editor, and selected Cancel. The test app recorded the cancellation. A separate status call confirmed no active lease or pending consent.

An earlier click after a fresh capture was rejected because the inspection was tied to the previous frame. A mouse click in a separate attempt did not open the dialog. Inspecting and clicking on the same frame succeeded. Some actions required an additional ChatGPT confirmation.

**Native app switching.** An authenticated local MCP test minimized a disposable viewer, switched to an independently trusted editor, typed text and returned to the same viewer. The test verified restoration, a fresh capture and the retained selection. It also checked stale tickets and frames, denied input outside the selected app’s permissions and rejected text readback during standing access.

**Installation.** The isolated installer upgraded RC5, rolled back, reinstalled, repaired and uninstalled. Rollback removed approvals containing the new attended permissions and preserved the compatible app approval. Emergency stop stayed latched across upgrade, rollback and repair.

## RC5 results

The Windows suite passed 39 tests covering application and folder operations. Native tests used disposable apps and a separate installation. An attended control test verified that the target stayed in the foreground and password fields were excluded. A fresh capture showed each change after clicking, right-clicking, double-clicking and dragging.

The installer upgraded an isolated RC4 installation, rolled back to RC4, reinstalled, repaired and uninstalled. Emergency stop stayed latched across upgrade, rollback and repair.

The Windows worker passed an authenticated local MCP test using two disposable native apps with separately signed grants. The test clicked a control in the viewer, switched to the editor and typed synthetic text, then switched back and verified the viewer’s retained state. Each app had its own input scopes. The worker rejected retired tickets, an out-of-scope window, a frame from before the switch, and actions outside the destination grant. The test used local OAuth fixtures and fresh PNG captures.

**Regular ChatGPT Instant on the web.** An isolated RC5 installation paired through a private tunnel. In an attended session, ChatGPT used `inspect_controls` and `click_control` on a disposable viewer, confirmed the changed button in a fresh capture and released the session.

In a separate standing session, ChatGPT selected the viewer button, switched to a separately trusted editor and typed a short synthetic note. It verified the note in a new capture, switched back to the existing viewer, confirmed the selection persisted and released the session. The final status was inactive. Local records confirmed the viewer and editor actions and three leases for the round trip.

**Limitations observed.** An earlier attempt to return to a minimized viewer left it bound without focus or a usable capture. ChatGPT also blocked a cleanup call in that attempt. The test connection and grants were revoked locally. A later run from fresh windows completed the round trip. ChatGPT can request separate confirmations for actions, including switching, typing and release.

The animated trip is an illustration. The hosted tests used the disposable viewer and editor. The browser search, combined folder and browser workflow and phone access remain unverified.

## RC4 folder results

| Check | Observed result |
| --- | --- |
| Direct file operations | Real disposable NTFS folders passed listing, UTF-8 reading, folder and file creation, hash-checked edit, backup restore, copy and handle-based rename. |
| Scoped Explorer | The installed worker opened a fresh Explorer window, navigated to a granted subfolder, verified the listing, and opened a temporary text preview in Notepad. The original text file was unchanged. |
| Boundary tests | Traversal, junctions, hard links, alternate streams, a replaced root, an out-of-scope native location and an added Explorer tab were rejected. The added-tab fixture required a separate local close after the rejection was verified. |
| Authentication and stop | Local tests rejected an unpaired or expired credential, modified grants, missing capabilities and revoked trust. An installed authenticated HTTP MCP test verified the stop latch and then rejected a revoked bearer. |
| Installation and privacy | The ZIP installed in an isolated per-user test folder. Setup displayed the separate folder permissions controls. Uninstall removed the profile state. The dependency audit found no known vulnerabilities. The bundle passed the release allowlist and privacy scan. |

The RC4 folder acceptance used the installed runtime through a local authenticated MCP fixture. Hosted regular ChatGPT validation comes from RC3’s application workflow. RC4’s new folder tools were tested locally through authenticated MCP. Neither release includes a phone-specific acceptance test. Windows denied creation of a symbolic-link fixture in the standard-user session. A real junction exercised the reparse-point denial.

## RC3 results

| Check | Observed result |
| --- | --- |
| Pair once and trust once | The owner approved the ChatGPT pairing and one Paint grant. The local audit recorded one pairing and a single signed grant revision across three standing leases. |
| Mouse and vision | Regular ChatGPT discovered Paint, acquired standing access, launched and bound the window, selected the red swatch with a mouse click, and verified the new selection in a fresh capture. |
| Reconnect and keyboard | The original tunnel runtime and worker exited. A fresh ChatGPT conversation on the same linked connection used the restarted worker and reused the grant without a Windows prompt. ChatGPT pressed Ctrl+A and verified the selection border in a new capture. |
| Cleanup | Two longer runs returned `native_session_denied` on `release`. Each following `status` call showed `active: false`. A separate acquire-and-release check succeeded and confirmed inactive status. The cause of the two denials was not established. The blank canvas was closed without saving and the temporary connection was disconnected. |
| Security regression tests | Automated tests cover owner and app binding, signed grant tampering, expiry and revocation, bearer refresh and replay rejection, persistent stop, stale frames, and window and input guards. Earlier native testing exercised physical takeover. |
| Client coverage | The hosted Paint workflows ran in ordinary ChatGPT web conversations using GPT-6 Instant. RC3 has no separate phone-specific acceptance result. |

Thirty automated tests passed. The dependency audit found no known vulnerabilities in the 31 locked dependencies at the time of testing. The isolated per-user install exercised installation, repair and removal of local settings and pairing state.

Region capture, right-click, double-click, drag and scoped key handling have automated protocol or guard coverage. The hosted RC3 Paint run exercised a single click, a fresh window image and Ctrl+A. [What to do if release is denied](CONNECT.md#troubleshoot)

## Earlier release evidence

| Capability | Evidence |
| --- | --- |
| Windows application discovery and MCP catalog | Local Windows discovery found registered packaged apps and desktop shortcuts, including Paint, Notepad, Spotify, Firefox, Steam and a Blender launcher. Remote discovery returned only the apps approved for the test. A regression test adds new catalog entries without source changes. |
| Typed mouse, keyboard, image and release tools | An actual local MCP exchange against an inert test app exercised discovery, launch, binding, fresh PNG, one-use mouse frame, stale-frame recovery, text, Enter and release. |
| Identity, focus, permission and stop guards | Focus replacement, unrelated mouse target, application scope, permission edits, mixed-origin pixel mapping and stop during consent have automated regression checks. |
| Windows installer | An isolated product folder exercised hash-locked installation, upgrade from v0.1.0rc1, fail-closed settings on rollback, preservation of settings on repair, and both uninstall modes. Uninstall refused to proceed while Settings was open and succeeded once it closed. A synthetic Windows Credential Manager round trip exercised save, read and removal. |
| Codex | The authenticated local Codex CLI called `status` and `discover_apps` through stdio in a temporary session. No app-control approval was exercised through Codex. |
| Native regular ChatGPT mouse and vision | In v0.1.0rc2, ChatGPT discovered Paint, got local consent, launched and focused its window, bound a capture, selected the grey swatch with a mouse click, and verified the new colour in a fresh image. ChatGPT then released the session and confirmed it was inactive. The blank canvas remained untouched. |
| Third-party Windows application | Regular ChatGPT used the unmodified installed v0.1.0rc2 MCP worker to discover and control a disposable VLC copy through a separately approved app grant. It launched, bound and captured VLC, clicked the playlist toggle, verified the empty playlist in a fresh capture, then released the lease and confirmed inactive status. |
| Native regular ChatGPT keyboard and vision | In v0.1.0rc1, an attended Notepad test verified typed synthetic text in a fresh capture, released the session, and discarded the unsaved document. In v0.1.0rc2, Notepad was discovered, launched, bound, captured and released. The hosted client stopped before typing, so this run did not re-verify keyboard input end to end. |
| Windows takeover | Physical revocation and stale-ticket rejection were observed in an earlier native Windows run of the input backend. The candidate has automated regression coverage for cancellation, expiry and local revocation. |
| Platform coverage | Windows 11 x64 is the initial target. Windows 10, ARM64, server desktops, elevated applications and multi-user remote access remain outside the verified platform coverage. |

Seventeen automated tests passed. The dependency audit found no known vulnerabilities in the RC2 lock at the time of testing.

Catalog discovery establishes that a Windows entry exists. It does not establish that every version of an app can be launched, bound, captured and controlled. Spotify playback, Firefox and Steam navigation, and Blender control still need separate acceptance. One Blender build used a launcher with a separate console-subsystem executable, which is outside the direct GUI executable rules. A future compatibility change needs a way to bind the child GUI's exact identity without authorising consoles or inheriting the launcher's permission.

Explorer remains outside the general app catalog. RC4 adds dedicated folder navigation and a bounded text preview through its separate folder tools. Explorer screen capture remains outside those tools. [RC4 folder results](#rc4-folder-results)
