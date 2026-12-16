# Connect local Codex

Install Windows Operator and enable the desired app in local Setup. Run this PowerShell command in the local Windows session to register a distinct Codex MCP entry.

```powershell
$launcher = Join-Path $env:LOCALAPPDATA 'Lukshys\WindowsOperator\launch.py'
codex mcp add windows-operator -- py -3.15 -E -s -B $launcher stdio
codex mcp list
```

Restart the Codex session and use `/mcp` to inspect its tool list. Ask for the same bounded Calculator discovery and control test. The stdio process starts locally, without a Platform key or hosted tunnel. Run either the local or hosted Operator client for a profile at a time. Shared data and tool configuration depend on the Codex host. [Codex MCP documentation](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

Codex's separately configured coding tools can modify files or run authorised commands under Codex's own policy. Windows Operator adds application-window vision and input within the local grant. Remove the `windows-operator` entry before uninstalling.

```powershell
codex mcp remove windows-operator
```
