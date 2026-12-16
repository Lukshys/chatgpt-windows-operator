# Validation and known limitations

This is a developer preview for standard-user Windows 11 x64. The attended Paint test used regular ChatGPT web and the installed v0.1.0rc2 candidate through a private Secure MCP Tunnel. The test used the ordinary application tools and required local Windows approval.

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
| Platform coverage | Windows 11 x64 is the initial target. Windows 10, ARM64, server desktops, elevated applications, phone-originated interaction, recurring trusted-app access and multi-user remote access are unverified. |

Seventeen automated tests passed. The dependency audit found no known vulnerabilities in the RC2 lock at the time of testing.

Catalog discovery establishes that a Windows entry exists. It does not establish that every version of an app can be launched, bound, captured and controlled. Spotify playback, Firefox and Steam navigation, and Blender control still need separate acceptance. One Blender build used a launcher with a separate console-subsystem executable, which is outside the direct GUI executable rules. A future compatibility change needs a way to bind the child GUI's exact identity without authorising consoles or inheriting the launcher's permission.

File Explorer needs a separate folder permission. A local Windows probe found a native folder window and navigated it into a synthetic child folder while keeping the same window identity. Explorer capture, safe navigation from regular ChatGPT and approved document handoff still need acceptance. The candidate does not enable Explorer through the general catalog.
