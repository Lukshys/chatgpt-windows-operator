# Connect local Codex

The main setup uses regular ChatGPT. Local Codex is an optional attended connection for the same Windows app tools. Install Windows Operator, enable an app in local Setup, and run these PowerShell commands on that PC to register the Codex entry. [Regular ChatGPT setup](CONNECT.md)

```powershell
$launcher = Join-Path $env:LOCALAPPDATA 'Lukshys\WindowsOperator\launch.py'
codex mcp add windows-operator -- py -3.15 -E -s -B $launcher stdio
codex mcp list
```

Restart the Codex session and use `/mcp` to inspect its tool list. Ask Codex to discover the approved apps. To try input, use a blank app window and approve its attended Windows session. The stdio process starts locally and needs no Platform key or hosted tunnel. Run one Operator client per local profile at a time. [Codex MCP documentation](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

Codex's separately configured coding tools can modify files or run authorised commands under Codex's own policy. Windows Operator adds application-window vision and input within the local grant. Remove the `windows-operator` entry before uninstalling.

```powershell
codex mcp remove windows-operator
```
