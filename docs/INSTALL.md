# Install and maintain Windows Operator

## Before you start

- Check **Settings → System → About** for an x64-based processor and Windows 11 OS build 26100 or later. Use your normal Windows account.
- Install 64-bit Python 3.15 with the `py` command and Tcl/Tk support. In PowerShell, run `py -3.15 -m tkinter` and close the small test window when it opens. If it fails, check that the Python launcher and Tcl/Tk components are installed. [Python for Windows](https://www.python.org/downloads/windows/) · [Tkinter verification](https://docs.python.org/3.15/library/tkinter.html)
- Check **Plugins → Add → Add custom MCP server** in the ChatGPT web workspace you want to use. OpenAI documents full custom MCP support on web for Business and Enterprise/Edu, subject to workspace and role permissions. You will also need your own Secure MCP Tunnel and runtime key. [Current ChatGPT availability](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt#availability-and-requirements) · [Connection guide](CONNECT.md)

## Download and verify RC6

Put the installer ZIP and `SHA256SUMS.txt` in the same folder. [Download the ZIP](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc6/windows-operator-v0.1.0rc6-win-x64.zip) · [Download the checksum](https://github.com/Lukshys/chatgpt-windows-operator/releases/download/v0.1.0rc6/SHA256SUMS.txt)

Open PowerShell in that folder and run the following command.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\windows-operator-v0.1.0rc6-win-x64.zip'
```

The hash should match the entry for the RC6 ZIP in `SHA256SUMS.txt` from the same release. Capitalisation of the hash is immaterial. If the values differ, download the matching assets again before running the installer. [Release page](https://github.com/Lukshys/chatgpt-windows-operator/releases/tag/v0.1.0rc6)

## Install and reopen Setup

1. Extract the ZIP into a folder you own. Open the extracted `windows-operator` folder and double-click **Install.cmd**.
2. Choose **Install, update, or repair**. Setup installs for your Windows account, fetches hash-locked dependencies and checks local MCP discovery before activating the installed version.
3. Use the Setup window to pair ChatGPT and configure apps. To reopen Setup later, paste `%LOCALAPPDATA%\Lukshys\WindowsOperator` into the File Explorer address bar, press Enter, and double-click **Settings.cmd**. [Pair ChatGPT and approve applications](CONNECT.md)

The installer starts with zero enabled apps. You choose when to start the private connection from Setup. With the hosted connection stopped, **Check MCP** tests local discovery. A result of zero authorised apps is expected on a fresh install. To check hosted access, pair ChatGPT and try one approved app. [First-run Paint check](CONNECT.md#first-run-paint-check) **Test Calculator** is an optional local diagnostic for an approved Calculator install.

Open **Folder permissions…** after pairing to configure a separate signed grant for Explorer and file operations. [Folder permissions](FOLDERS.md)

## Update, repair or roll back

Close Setup and any Codex session that owns the Operator worker. Verify and extract the desired installer ZIP, then choose **Install, update, or repair**. Setup checks the new installation before switching to it. Reopen Setup and start your private connection again.

Use **Roll back** to switch to the previous verified slot. When reverting from RC6 to RC2–RC5, Setup removes app approvals that used either new attended permission. Review and reapprove those apps in the older version. An emergency stop survives repairs and restarts. Setup blocks a rollback to a version without that safeguard while the stop is latched. RC1’s older schema clears newer-format app approvals on rollback. [Compare releases](VERSIONS.md)

You can refresh the app catalog after installing or updating an app. If a desktop executable has changed, review the new identity, save its permissions again and renew standing access as needed. [Application permissions](CONNECT.md#3-approve-applications)

## Uninstall

1. If you are retiring the connection, choose **Forget saved connection** in Setup and disconnect the named plugin in ChatGPT.
2. Close Setup and any local client using Operator. Run **Install.cmd** from the extracted installer and choose **Uninstall**.
3. Choose whether to keep your app settings and saved connection. Choose removal to clear local settings, pairing, folder grants and Operator’s local file backups. Files you created or edited in approved folders remain in place. Remove the named Codex MCP entry if you configured it. [Codex removal](CODEX.md)

For offline installation, supply the exact compatible dependency wheels to Setup with its `--wheelhouse` option.
