# Permission and security model

The worker runs as the ordinary user on the unlocked Windows desktop. The installer initially enables zero applications. A local settings choice establishes which app and action classes the remote caller can request. It never grants a lease. The person at Windows must separately approve each app session, and can decline the visible prompt.

- A lease binds one supported app identity and an exact user session. It lasts 180 seconds by default, with a local range of 60–240 seconds. A requested, expired or revoked grant cannot authorise native actions. Changing local settings invalidates the grant.
- Capture targets the bound application window. Window identity, live session and image geometry are checked before pointer or keyboard dispatch. Pointer actions require window vision and a current one-use frame. Input requires focus, supported Windows integrity and point hit-testing. Denials do not replay previously attempted native actions.
- Physical keyboard input, a deliberate pointer movement or a click triggers takeover. The `stop` tool, local permission changes and ending the runtime provide separate revocation paths. Unexpected windows, privilege prompts, lock screen and identity loss are grounds for stopping the operation. Release clears the lease and leaves the app open.
- Private stdio deployments require one owner and one runtime. The short-lived ticket is valid only in the issuing worker. Keep it in tool calls to that worker, out of text, logs and other destinations. The OpenAI outbound tunnel is opt-in, authenticated and private. There is no public HTTP listener.
- Choose a clean app window before approving. Screenshot content crosses to the client. The program does not save routine screenshots or run a background uploader.

Software install/update approval, remote administration, elevated windows and arbitrary desktop access are separate capabilities outside this project. The installer updates Windows Operator only through a local owner-initiated operation.
