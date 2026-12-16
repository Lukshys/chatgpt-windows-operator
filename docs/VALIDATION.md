# Validation and known limitations

This is a developer preview. The application-control test used ordinary ChatGPT web and the release candidate installed on standard-user Windows 11 x64. It demonstrated Notepad discovery, fresh launch, focus and window binding, vision, keyboard input, visual verification and cleanup through the ordinary MCP tools.

| Capability | Evidence |
| --- | --- |
| Windows application discovery and MCP catalog | Local Windows stdio discovery was verified for Calculator and Notepad. |
| Typed mouse, keyboard, image and release tools | An actual local MCP exchange against an inert test app exercised discovery, launch, binding, fresh PNG, one-use mouse frame, stale-frame recovery, text, Enter and release. |
| Identity, focus, permission and stop guards | Focus replacement, unrelated mouse target, application scope, permission edits, mixed-origin pixel mapping and stop during consent have automated regression checks. |
| Windows installer | An isolated Windows profile folder exercised hash-locked installation, repair, slot rollback, preservation of app settings and both removal modes. A synthetic Windows Credential Manager round trip exercised save, read and removal. |
| Codex | The authenticated local Codex CLI called `status` and `discover_apps` through stdio in a temporary session. No app-control approval was exercised through Codex. |
| Native regular ChatGPT | An attended Notepad test used the ordinary installed tool catalog. The first image showed an empty document. The final image showed `Windows Operator verification 2468`. The native release succeeded, ChatGPT reported inactive status, and the synthetic document was discarded without saving. |
| Windows takeover | Physical revocation and stale-ticket rejection were observed in an earlier native Windows run of the input backend. The shipped candidate has automated regression coverage for cancellation, expiry and local revocation. The Notepad run exercised normal release. |
| Platform coverage | Windows 11 x64 is the initial target. Windows 10, ARM64, server desktops, elevated applications, phone-originated interaction and multi-user remote access are unverified. |

Twelve automated tests passed, and the reviewed hash-locked dependencies had no known vulnerabilities in the package audit at the time of testing.
