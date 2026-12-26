# Build and validate a release

Build from a fresh checkout containing only the files in the release manifest. Download the pinned Windows x64 CPython 3.15 dependency wheels from their package index. Generate `requirements.lock` and `THIRD-PARTY.md` with `tools/lock_wheels.py`. Review changed declared licences before accepting a new lock. The distribution uses hash-pinned dependencies fetched from PyPI and ships no dependency wheels or tunnel binary.

Rebuild a published ZIP from its exact tag. RC6 retains the reviewed animated GIF from RC5. Check the separate MP4 asset against the same synthetic storyboard and verify its checksum.

On Windows, run `python -E -s -B tests/test_operator.py` and `python -E -s -B src/diagnose.py --smoke`. Run one real multi-call workflow through regular ChatGPT using the extracted installer and a harmless supported application. Check discovery, launch, focus and vision, mouse or keyboard input, fresh visual verification and cleanup. Test stale frames, scope denial, expiry, stop, takeover and release. Exercise clean install, repair, rollback and uninstall, keeping settings and unrelated runtime files on the appropriate paths.

For a release that enables trusted-app access, use the installed build through the regular ChatGPT MCP connection. Verify that a signed grant covers the same approved app across separate leases, that another connection or app cannot use it, and that expiry, revocation, a changed executable, physical takeover and a latched stop all block further input. Use the existing supported MCP connection for desktop or mobile ChatGPT. A separate phone demonstration is optional. Record mobile availability and any mobile workflow actually exercised.

Prepare the ZIP and `SHA256SUMS.txt` with `python -E -s -B tools/package.py dist` after checking the exact candidate. Inspect the archive and Git index, including all hidden entries. Compare archive contents and SHA-256 from a clean extraction. Download the assets from GitHub and compare them to the approved digest. For private pre-releases, verify the release with an authorised account. Check unauthenticated access before any public launch.

For RC4, retain the hosted RC3 app-control evidence and record the new folder workflow separately. RC4’s release checks use the installed runtime through authenticated local MCP, real Explorer interaction, native permission denial tests, and an isolated install and uninstall. Compare a final documentation-only rebuild with the tested executable sources.

For RC5, test attended control inspection and clicking separately from standing app switching. Use two independently trusted apps, verify the destination and the return capture, then release and check status. Record any confirmation prompts and activation failures.

For RC6, check layout typing, interrupted input, readback, password and read-only exclusion, owned dialog scope and minimized window restoration. Test an older profile and rollback with the new permissions enabled. Verify the version guide and repeat the attended editor workflow through regular ChatGPT.

Record which tests ran, which compatibility claims are supported, and what remains experimental. A release is blocked by an unverified primary workflow, wrong-window input, an unauthorised capture, failed revocation or a privacy finding.
