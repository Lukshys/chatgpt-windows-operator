# Install and maintain Windows Operator

Extract the installer ZIP to a folder you own. Use `Get-FileHash -Algorithm SHA256` to verify the download against the release checksum. Run `Install.cmd` as a standard user and choose **Install, update, or repair**. Setup installs no background service and opens no remote connection until you explicitly start one. Dependencies come from their upstream Python packages through a hash-locked wheel install. For a disconnected machine, download the exact compatible wheels separately and pass `--wheelhouse` in the CLI.

**Reopen Setup** with `Settings.cmd` in the installed per-user folder under `LOCALAPPDATA/Lukshys/WindowsOperator`. Search the discovered app list, select an app, set its vision, mouse and keyboard permissions, and save. An app update can change a desktop executable's identity. Refresh the catalog and review the changed identity before granting it again. Credentials, if saved, live in the current user's Windows Credential Manager. **Check MCP** verifies discovery of locally authorised apps independently of a tunnel. **Test Calculator** is an optional diagnostic.

For repeat control through regular ChatGPT, use **Pair ChatGPT** once with your private connection. Select a saved app, choose **Trust selected app** and set its expiry. Use **Revoke app trust** to end standing access or **Forget saved connection** to revoke the pairing. Apps with only saved permissions use attended sessions. [Connect regular ChatGPT](CONNECT.md)

The [example settings](../examples/settings.example.json) start with no activated app grants. Setup enables no applications until you save your choices. The new catalog preserves compatible packaged grants from the first pre-release. Rolling back to v0.1.0rc1 after saving new-format grants clears its app approvals so its older schema can start safely.

Some Start entries point to an intermediary launcher. When Setup finds a compatible sibling on disk, it offers a separately named **direct executable** entry. Select and verify that identity locally if you want to control the app window. Approval of a launcher does not grant control of its child processes.

**Update or repair.** Close Settings to stop its private connection. Close any local Codex process that still owns the MCP worker. Extract a verified bundle and run **Install, update, or repair**. Setup creates a new isolated version, verifies its packages and runs discovery before changing the selected version. Restart the client to reload the tools. Use **Roll back** to switch to the previous verified slot if needed.

**Emergency stop.** Select **Emergency stop** in Settings or call `stop` from the connected client. The stop remains in effect across worker restarts and repairs. To resume, select **Restore control** in local Windows Settings and start a new app session. Setup blocks rollback to an older version without emergency stop while the latch is set.

**Uninstall.** Close Settings and any local client using Operator. Run `Install.cmd` from the extracted bundle and choose **Uninstall**. Choose whether to retain app settings and saved connection. Remove the specifically named plugin or Codex MCP entry after testing. Other client entries and applications are preserved by the installer. Setup refuses linked or unfamiliar product locations.
