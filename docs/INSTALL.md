# Install and maintain Windows Operator

## Before you start

- Use Windows 11 x64 build 26100 or later and a normal Windows user session.
- Install 64-bit Python 3.15 with the `py` launcher and Tcl/Tk support. [Python for Windows](https://www.python.org/downloads/windows/)
- For a regular ChatGPT connection, you also need access to private custom MCP connections in ChatGPT web and your own Secure MCP Tunnel. [ChatGPT setup](CONNECT.md)

## Download and verify RC3

Use the matching checksum file for any separately supplied RC4 candidate. The published RC3 links below refer to the RC3 installer.

Put the installer ZIP and `SHA256SUMS.txt` in the same folder. [Download the ZIP](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/windows-operator-v0.1.0rc3-win-x64.zip) · [Download the checksum](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc3/SHA256SUMS.txt)

Open PowerShell in that folder and run the following command.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\windows-operator-v0.1.0rc3-win-x64.zip'
```

The hash should match the entry for the ZIP in `SHA256SUMS.txt`. The published RC3 ZIP has SHA-256 `d7e5b0eab1d138c4b6acd6d3effd47475cfd4b1b6528fc7e611b778b38db77b1`. Capitalisation of the hash is immaterial. If the values differ, download the matching assets again before running the installer. [Release page](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc3)

## Install and reopen Setup

1. Extract the ZIP into a folder you own. Open the extracted `windows-operator` folder and double-click **Install.cmd**.
2. Choose **Install, update, or repair**. Setup installs for your Windows account, fetches hash-locked dependencies and checks local MCP discovery before activating the installed version.
3. Use the Setup window to pair ChatGPT and configure apps. To reopen it later, run **Settings.cmd** from `%LOCALAPPDATA%\Lukshys\WindowsOperator`. [Pair ChatGPT and approve applications](CONNECT.md)

The installer starts with zero enabled apps. You choose when to start the private connection from Setup. **Check MCP** tests local MCP discovery with the hosted connection stopped. **Test Calculator** is an optional local diagnostic for an approved Calculator install.

In the RC4 candidate, open **Folder permissions…** after pairing to configure a separate signed grant for Explorer and file operations. [Folder permissions](FOLDERS.md)

## Update, repair or roll back

Close Setup and any Codex session that owns the Operator worker. Verify and extract the desired installer ZIP, then choose **Install, update, or repair**. Setup checks the new installation before switching to it. Reopen Setup and start your private connection again.

Use **Roll back** to switch to the previous verified slot. An emergency stop survives repairs and restarts. Setup blocks a rollback to a version without that safeguard while the stop is latched. RC1’s older schema clears newer-format app approvals on rollback. [Existing releases](https://github.com/Lukshys/chatgpt-windows-operator/releases)

You can refresh the app catalog after installing or updating an app. If a desktop executable has changed, review the new identity, save its permissions again and renew standing access as needed. [Application permissions](CONNECT.md#3-approve-applications)

## Uninstall

1. If you are retiring the connection, choose **Forget saved connection** in Setup and disconnect the named plugin in ChatGPT.
2. Close Setup and any local client using Operator. Run **Install.cmd** from the extracted installer and choose **Uninstall**.
3. Choose whether to keep your app settings and saved connection. Choose removal to clear local settings and pairing state. Remove the named Codex MCP entry if you configured it. [Codex removal](CODEX.md)

For offline installation, supply the exact compatible dependency wheels to Setup with its `--wheelhouse` option.
