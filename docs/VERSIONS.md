# Which Windows Operator release should I use?

**Start with [RC6](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc6)** for a new installation. It includes the earlier app and folder tools. You can still approve one session at a time. Choose an older release when you need to reproduce a particular issue or return to a build you already tested.

All six releases are previews for Windows 11 x64. Check the [installation requirements](INSTALL.md#before-you-start) before downloading. Regular ChatGPT needs a workspace that permits custom MCP servers and a private tunnel. [Local Codex setup](CODEX.md) uses attended app sessions.

## Choose by task

| What you want to do | Earliest release | What to know |
| --- | --- | --- |
| Try Calculator or type in Notepad | [RC1](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc1) | The first preview supported these two Store apps. Use it to reproduce the original workflow. |
| Find compatible installed apps and approve a single session | [RC2](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc2) | Adds the broader Windows app catalog. Use it to compare an attended session with a newer build. |
| Reuse an app permission after reconnecting | [RC3](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3) | Adds local pairing, signed expiring app grants and a persistent emergency stop. Also adds region captures, drag, more mouse actions and editing shortcuts. |
| Browse a folder, preview a text document or edit files | [RC4](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc4) | Adds separate folder grants and a dedicated Explorer window. Use it as a baseline for testing folder operations. |
| Identify an accessible control or switch between trusted apps | [RC5](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc5) | Adds attended control inspection and clicking, plus switching between independently trusted apps in a standing session. |
| Type using the active keyboard layout, read a focused editor or work with a modal dialog | [RC6](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc6) | Adds keyboard-layout typing, optional attended text readback and owned dialogs. Improves the return to a minimized window. |

The earliest release column shows when a feature arrived. **RC6 includes every feature in the table.**

## Match permissions to the job

- **One session.** Choose attended approval when you want a Windows prompt for each session. For a verified control click, enable Vision and Mouse and use attended approval.
- **Editor and dialog work.** In RC6, explicitly enable **Read focused text** or **Owned dialogs** with Vision. Both are for attended sessions. [Editor setup](CONNECT.md#work-with-an-editor-and-its-dialogs)
- **Recurring app use.** Trust each app independently in Setup. A standing session can switch among trusted apps. Each switch retires the previous ticket and frame. Capture the destination before clicking.
- **Files only.** Approve a folder separately and choose only the operations you need. Explorer navigation and text preview work within that folder. Close the Explorer session before starting app control. [Folder permissions](FOLDERS.md)

## What was tested?

| Release | Evidence |
| --- | --- |
| RC1 | Regular ChatGPT typed sample text into Notepad and checked it in a fresh capture. |
| RC2 | Regular ChatGPT used Paint and changed the playlist view in a disposable VLC installation. |
| RC3 | Regular ChatGPT reused a signed Paint grant after a worker restart. Two longer runs reported a release denial even though status showed an inactive session. |
| RC4 | Authenticated local MCP tests exercised Explorer and file operations on a disposable folder. |
| RC5 | Regular ChatGPT Instant clicked an accessible control and completed a viewer → editor → viewer round trip. An earlier minimized window prevented a return capture. |
| RC6 | Regular ChatGPT Instant verified keyboard typing, focused text and a dialog’s owner. Local Windows tests restored a minimized viewer after an app switch. |

The animated trip in the README illustrates a possible workflow. Browser search and phone control still need separate tests. Check the [validation notes](VALIDATION.md) for the tested scenarios and limitations.

## Before going back to an older version

Use **Roll back** in Setup for the previous verified installation. A latched emergency stop blocks rollback to a version that lacks that protection. Rolling back to RC2–RC5 removes app approvals using either of the new RC6 permissions. Returning to RC1 clears newer app approvals. Review the [update and rollback guide](INSTALL.md#update-repair-or-roll-back) first.
