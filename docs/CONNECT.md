# Connect regular ChatGPT

The intended client is an ordinary ChatGPT conversation in a web browser. Custom MCP availability depends on the account, workspace and role. Check the current [ChatGPT custom MCP documentation](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt). The Windows desktop must remain unlocked for control.

## 1. Prepare an owner-only connection

1. Open the [Platform Tunnels settings](https://platform.openai.com/settings/organization/tunnels) with the intended account. Use a private Secure MCP Tunnel explicitly associated with the ChatGPT workspace. The runtime key and ChatGPT operator need **Tunnels Read + Use**. Ask the workspace administrator if your account cannot create a private custom MCP connection. [Permission and association requirements](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels#permissions-and-access)
2. Obtain the official Windows x64 [companion client v0.0.21](https://github.com/openai/tunnel-client/releases/tag/v0.0.21), verify the release archive checksum, and extract it. Setup verifies the executable against the pinned build. Use one client per tunnel for stdio. Keep the tunnel and plugin accessible only to the owner. [Stdio deployment limits](https://github.com/openai/tunnel-client/blob/v0.0.21/docs/configuration.md#stdio-deployment-limits)
3. In Windows Operator Setup, choose the executable and fill the masked tunnel ID and restricted runtime key. Optional storage uses Windows Credential Manager for the current Windows user. Stop the client before changing credentials. Leave **Save connection** unchecked to use the values only for the run. The client makes an outbound connection to OpenAI. The diagnostics bind only to Windows loopback.

## 2. Pair the Windows PC and ChatGPT

1. In Windows Setup, select **Pair ChatGPT** and wait for **Ready for one local ChatGPT pairing**. Keep Setup running. Open [ChatGPT Plugins](https://chatgpt.com/plugins) in a browser on the Windows PC for this one-time step.
2. Select **Add → Add custom MCP server**. Name it **Windows Operator**, select **Tunnel**, and choose the same private tunnel. Choose **OAuth** with discovered **Dynamic Client Registration**. Leave `operator:control` enabled and add `offline_access` under **Base scopes** to allow renewal. Keep the runtime key in Windows Setup.
3. Review the notice, create the private plugin and connect it for your account. Approve the Windows pairing prompt for the connection you just started. Pairing uses the current Windows account and an approval page on Windows loopback. It requires no additional user account.
4. Select your app in Setup, save its permissions, then choose **Trust selected app** and set its expiry. The paired connection can request a standing session for that app while the Windows desktop is unlocked.
5. After an ordinary connection interruption, choose **Start private connection** and use the same linked ChatGPT plugin. To remove access, use **Forget saved connection** in Windows Setup to revoke the local pairing, then disconnect the plugin in ChatGPT. Reconnecting after revocation requires pairing again.

### Attended-only option

1. For sessions that always require a local app prompt, select **Start private connection** before pairing an install, then open [ChatGPT Plugins](https://chatgpt.com/plugins). Select **Add → Add custom MCP server**.
2. Name it **Windows Operator**, select **Tunnel** and choose your private tunnel or use its ID in the form. The installer key goes only into the Windows Setup window. For this single-owner stdio setup, the optional upstream authentication choice is **No authentication**, while the Secure MCP Tunnel and workspace enforce access. If the workspace requires additional upstream authentication or multiple people can use the tunnel, do not connect this preview. [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
3. Review the risk notice and create the private plugin. Connect it for your account. Open an ordinary new conversation and select the plugin with `@` when invoking it. Keep Windows Setup open. Do not publish the plugin to a store or workspace.

## 3. Test a normal multi-step workflow

1. In Windows Setup, select and authorise a compatible installed app. This example uses Notepad with a new blank document and no other open tabs. Ask ChatGPT to call `discover_apps`, then use the app reference it returns with `acquire`. Choose standing approval only through a paired connection for a trusted app. For an attended session, approve the local prompt if it shows the expected app, installed identity and permission scopes. Refresh a cached ChatGPT plugin tool list after upgrading from an older version.
2. Have ChatGPT call `launch_app`. If required, use `list_windows` until the verified Notepad window appears. Use `bind_window` on that ID. Check that the Notepad document is blank in the returned window PNG.
3. Ask ChatGPT to use `type_text` to enter `Windows Operator verification 2468`. Follow with a fresh `capture_window` and verify the exact phrase in the displayed image.
4. Finish with `release`, then use `status` to check that the lease is inactive. `stop` is available to revoke access immediately. ChatGPT may ask for per-action confirmations. Check the app, action and destination before proceeding. Close the synthetic document without saving it.

## Troubleshoot

| Symptom | What to check |
| --- | --- |
| Add custom MCP server is missing | Verify the web client, eligible workspace and creator permissions. |
| OpenAI rejected the tunnel credential | Check that the same private tunnel is associated with the intended workspace and that the restricted runtime key is valid with Tunnels Read + Use. |
| The tunnel is missing or fails discovery | Verify workspace association, the runtime key's Read + Use scope, and only one active client. Local readiness alone does not establish hosted polling or discovery. |
| The tools are old | End the old runtime, reconnect the intended instance, and refresh the plugin's tool catalog where supported. Some clients cache tools. |
| Consent, app or focus denied | Verify local permission selection, unlock the PC and close unexpected dialogs. The exact selected app window must be foreground for input. |
| Frame or lease expired | Capture a new frame under the still-valid lease, or acquire a new local approval after the lease ends. Review the current UI before deciding whether to repeat input. |
| No image, or uncertain result | Use the Windows screen to verify actual state or stop. An input acknowledgement alone does not establish the outcome. |

Stop the private connection and disconnect the plugin after testing. If you forget saved connection details in Windows Setup, remove or rotate the associated credential separately in Platform when appropriate. Mobile setup and phone-originated control are not verified for this preview.

## Mobile and away-from-PC use

Connect the plugin in ChatGPT web. Mobile access depends on ChatGPT client and workspace availability and uses the same connection. RC3 has no separate phone transport or verified phone-specific workflow. Keep the PC unlocked. ChatGPT may independently ask for confirmation on a tool call. [ChatGPT custom MCP availability](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
