# Install and maintain Windows Operator

Extract the installer ZIP to a folder you own. Use `Get-FileHash -Algorithm SHA256` to verify the download against the release checksum. Run `Install.cmd` as a standard user and choose **Install, update, or repair**. Setup installs no background service and opens no remote connection until you explicitly start one. Dependencies come from their upstream Python packages through a hash-locked wheel install. For a disconnected machine, download the exact compatible wheels separately and pass `--wheelhouse` in the CLI.

**Reopen Setup** with `Settings.cmd` in the installed per-user folder under `LOCALAPPDATA/Lukshys/WindowsOperator`. App policies live under this product folder. Credentials, if saved, live in the current user's Windows Credential Manager. Both are kept through successful updates. Use **Check MCP** to verify the local catalog independently of a tunnel. **Test Calculator** asks Windows for its own one-use approval and captures the final Calculator interface.

The [example settings](../examples/settings.example.json) show the local choices for an attended Calculator test. Setup enables no applications until you save your choices.

**Update or repair.** Stop the private connection and close any local Codex process that still owns the MCP worker. Extract a verified bundle and run **Install, update, or repair**. Setup creates a new isolated version, verifies its packages and runs discovery before changing the selected version. Restart the client to reload the tools. Use **Roll back** to switch to the previous verified slot if needed.

**Uninstall.** Stop the private connection and close the local client. Run `Install.cmd` from the extracted bundle and choose **Uninstall**. Choose whether to retain app settings and saved connection. Remove the specifically named plugin or Codex MCP entry after testing. Other client entries and applications are preserved by the installer. Setup refuses linked or unfamiliar product locations.
