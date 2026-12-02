# Publishing a FoulBrood II release

So the About box's **Check for updates** finds it:

1. Before packaging, set `VIEWER_VERSION` in `ui/version.py` to the new version (for example `1.1`).
2. On GitHub, go to Releases → **Draft a new release**.
3. Tag it with the same version: `v1.1`, or separate `v1.1-macos` and `v1.1-windows` releases.
4. Leave **"Set as a pre-release" unticked**. Check for updates ignores pre-releases and drafts.
5. Publish.
