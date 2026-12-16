# Connect regular ChatGPT

The intended client is an ordinary ChatGPT conversation in a web browser. Custom MCP availability depends on the account, workspace and role. Check the current [ChatGPT custom MCP documentation](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt). Windows stays unlocked with the owner present for application approvals.

## Mobile and away-from-PC use

Custom MCP connection setup is documented for ChatGPT web. Phone-originated operation and recurring trusted-app permissions remain unverified. The Windows approval in this candidate is required once per lease and covers multiple permitted tool calls. ChatGPT may independently ask for confirmation on a particular tool call. [ChatGPT custom MCP availability](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## 1. Prepare an owner-only connection

1. Open the [Platform Tunnels settings](https://platform.openai.com/settings/organization/tunnels) with the intended account. Use a private Secure MCP Tunnel explicitly associated with the ChatGPT workspace. The runtime key and ChatGPT operator need **Tunnels Read + Use**. Ask the workspace administrator if your account cannot create a private custom MCP connection. [Permission and association requirements](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels#permissions-and-access)
2. Obtain the official Windows x64 [companion client v0.0.21](https://github.com/openai/tunnel-client/releases/tag/v0.0.21), verify the release archive checksum, and extract it. Setup verifies the executable against the pinned build. Use one client per tunnel for stdio. Keep the tunnel and plugin accessible only to the owner. [Stdio deployment limits](https://github.com/openai/tunnel-client/blob/v0.0.21/docs/configuration.md#stdio-deployment-limits)
3. In Windows Operator Setup, choose the executable and fill the masked tunnel ID and restricted runtime key. Optional storage uses Windows Credential Manager for the current Windows user. Stop the client before changing credentials. Leave **Save connection** unchecked to use the values only for the run. Select **Start private connection**. The client makes an outbound connection to OpenAI. The diagnostics bind only to Windows loopback.

## 2. Add the private plugin

1. Open [ChatGPT Plugins](https://chatgpt.com/plugins) in the correct workspace. Select **Add → Add custom MCP server**.
2. Name it **Windows Operator**, select **Tunnel** and choose your private tunnel or use its ID in the form. The installer key goes only into the Windows Setup window. For this single-owner stdio setup, the optional upstream authentication choice is **No authentication**, while the Secure MCP Tunnel and workspace enforce access. If the workspace requires additional upstream authentication or multiple people can use the tunnel, do not connect this preview. [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
3. Review the risk notice and create the private plugin. Connect it for your account. Open an ordinary new conversation and select the plugin with `@` when invoking it. Keep Windows Setup open. Do not publish the plugin to a store or workspace.

## 3. Test a normal multi-step workflow

1. In Windows Setup, select and authorise a compatible installed app. This example uses Notepad with a new blank document and no other open tabs. Ask ChatGPT to call `discover_apps`, then use the app reference it returns with `acquire`. Approve the local prompt if it shows the expected app, installed identity and permission scopes. Refresh a cached ChatGPT plugin tool list after upgrading from an older version.
2. Have ChatGPT call `launch_app`. If required, use `list_windows` until the verified Notepad window appears. Use `bind_window` on that ID. Check that the Notepad document is blank in the returned window PNG.
3. Ask ChatGPT to use `type_text` to enter `Windows Operator verification 2468`. Follow with a fresh `capture_window` and verify the exact phrase in the displayed image.
4. Finish with `release`, then use `status` to check that the lease is inactive. `stop` is available to revoke access immediately. ChatGPT may ask for per-action confirmations. Check the app, action and destination before proceeding. Close the synthetic document without saving it.

## Troubleshoot

| Symptom | What to check |
| --- | --- |
| Add custom MCP server is missing | Verify the web client, eligible workspace and creator permissions. |
| The tunnel is missing or fails discovery | Verify workspace association, the runtime key's Read + Use scope, and only one active client. Local readiness alone does not establish hosted polling or discovery. |
| The tools are old | End the old runtime, reconnect the intended instance, and refresh the plugin's tool catalog where supported. Some clients cache tools. |
| Consent, app or focus denied | Verify local permission selection, unlock the PC and close unexpected dialogs. The exact selected app window must be foreground for input. |
| Frame or lease expired | Capture a new frame under the still-valid lease, or acquire a new local approval after the lease ends. Review the current UI before deciding whether to repeat input. |
| No image, or uncertain result | Use the Windows screen to verify actual state or stop. An input acknowledgement alone does not establish the outcome. |

Stop the private connection and disconnect the plugin after testing. If you forget saved connection details in Windows Setup, remove or rotate the associated credential separately in Platform when appropriate. Mobile setup and phone-originated control are not verified for this preview.
