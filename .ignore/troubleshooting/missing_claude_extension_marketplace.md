# Troubleshooting: "Missing Claude Extension in Marketplace" / "Failed to fetch"

## Problem Symptoms
When opening the **Extensions** tab in Antigravity IDE and searching for `claude` (or `cla`):
1. An alert banner displays:
   > *"Error while fetching extensions. Failed to fetch. Showing local extensions."*
2. Only locally installed extensions appear (e.g. `clangd`). The official **Claude Code** extension (`Anthropic.claude-code`) is nowhere to be found.
3. In Claude Code sessions or webviews, errors like `certificate is not yet valid` or `OAuth access token has expired` appear.

---

## Root Cause Analysis

| Factor | Value |
|---|---|
| **Local PC Clock** | **October 17, 2026** (11 days behind) |
| **Real World Date (Internet Time)** | **October 28, 2026** |
| **`open-vsx.org` SSL Certificate `NotBefore`** | **October 26, 2026** |
| **`code.claude.com` SSL Certificate `NotBefore`** | **October 23, 2026** |

Antigravity IDE is built on Electron/Chromium and uses **Open VSX** (`https://open-vsx.org/vscode/gallery`) as its default extension marketplace.

Because the local PC clock (Oct 17) is **before** the date when `open-vsx.org`'s SSL certificate was issued (Oct 26), Chromium strictly rejects the TLS handshake with `ERR_CERT_DATE_INVALID` / `certificate is not yet valid`. 

When the network fetch fails, the IDE automatically falls back to **"Showing local extensions"**, hiding the entire marketplace catalog.

---

## Solutions

### Fix 1: Synchronize Windows Date & Time (Permanent Fix)
Correcting the system clock immediately cures all certificate errors:

1. Right-click the Windows taskbar clock (bottom-right) $\rightarrow$ **Adjust date and time**.
2. If **Sync now** succeeds: Ensure date matches current internet time (**October 28, 2026**).
3. If **Sync now** times out:
   - Toggle **Set time automatically** to **Off**.
   - Under **Set the date and time manually**, click **Change**.
   - Change the day to **28** (or current date) and click **Change**.
   - Toggle **Set time automatically** back to **On**.
4. In Antigravity IDE, press `Ctrl+Shift+P` $\rightarrow$ run **`Developer: Reload Window`**.
5. The Extensions marketplace will instantly connect and display `Anthropic.claude-code`.

---

### Fix 2: Offline / Direct VSIX Installation (No Marketplace Needed)
If internet time cannot be synced immediately, install the extension directly from the command line:

```powershell
& "$env:LOCALAPPDATA\Programs\Antigravity IDE\bin\antigravity-ide.cmd" --install-extension "c:\Users\Gica\Downloads\Anthropic.claude-code-2.1.311@win32-x64.vsix"
```

Or from within Antigravity IDE:
1. Open the **Extensions** view (`Ctrl+Shift+X`).
2. Click the **`...`** (Views and More Actions) menu at the top-right of the Extensions panel.
3. Select **Install from VSIX...** and choose your `.vsix` file.

---

### Fix 3: Token Refresh Workaround for Claude Code
If Claude Code is already installed but prompts for login due to an expired token while the clock is desynchronized:

Run the native CLI with TLS validation relaxed to refresh the OAuth token:
```powershell
$env:NODE_TLS_REJECT_UNAUTHORIZED = "0"
& "$env:USERPROFILE\.antigravity-ide\extensions\anthropic.claude-code-2.1.311\resources\native-binary\claude.exe" -p "ping" --print
```
This updates `.credentials.json` with a fresh access token without failing on the SSL `NotBefore` gate.

