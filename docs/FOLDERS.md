# Folder permissions and File Explorer

RC5 uses the paired ChatGPT connection and grants folder access separately from application access. Start with a small test folder containing only data you’re comfortable sending to ChatGPT.

## Approve a folder

1. Pair ChatGPT in Windows Setup. Open **Folder permissions…**.
2. Choose an ordinary local folder and give it a short lower-case alias such as `examples`. The remote tools use the alias and relative names such as `notes/first.txt`.
3. Choose only the capabilities you need. Select **Trust folder** and set the expiry. Each signed grant covers one folder’s Windows identity, those capabilities, the paired connection and the expiry.
4. Use **Revoke folder trust** to end access to one folder, or **Emergency stop** to stop new app and folder operations. Re-pairing requires new grants. The folder tools require an authenticated paired connection.

## Use a dedicated Explorer tab

Ask ChatGPT to discover the folder alias and open it with the Explorer folder tool. It opens a fresh Explorer window, checks that it has one tab and verifies the displayed folder. It can navigate authorised subfolders, inspect their contents, open a selected text document and close that scoped window.

The tool uses verified relative destinations. Explorer’s sidebar, address bar, other tabs and arbitrary mouse or keyboard input are outside its remote controls. Changing the location or adding tabs makes the current view unusable by the tool. The result reports the verified folder relative to its alias. It does not capture the Explorer screen or return other Explorer windows.

**Open selected text documents** opens a temporary Notepad copy of bounded UTF-8 text. The source file is unchanged. The response reports when the preview was handed to Windows. A preview does not grant Notepad application control.

## Work with files directly

- **Browse** lists ordinary supported items and reports bounded file metadata and hashes. **Read** returns bounded UTF-8 text.
- **Create** allows new folders and text files. **Edit** requires the existing SHA-256 and keeps a Windows-protected backup before changing a text file. Use its backup ID and the current SHA-256 to restore it.
- **Copy** and **Move** separately authorise transferring supported file types inside a single granted folder tree. Supply the source SHA-256 and a new destination with the same extension. Move supports renaming. Existing destinations are rejected.

Each completed request returns a local audit receipt. Interrupted operations may leave a receipt that calls for verification. Check the actual file state before repeating an interrupted write. The grants and receipts are kept in the local Operator profile.

Folders must be on a fixed local drive and have ordinary, unlinked ancestors. Linked or protected paths, alternate data streams, hard-linked files, existing destinations and caller-supplied absolute paths are rejected. RC5 supports a limited set of file extensions. Remote deletion, arbitrary command execution, executable or script transfer, cross-grant moves, and direct reads of binary contents are outside that scope. Use Windows itself to manage the opened apps and windows as needed.

[Folder validation results](VALIDATION.md#rc4-folder-results)
