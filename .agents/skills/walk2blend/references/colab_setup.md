# Google Colab CLI Setup (One-Time)

1. Install the official Google Colab CLI via `uv` (or `pip install google-colab-cli`):
   ```powershell
   uv tool install google-colab-cli
   ```

2. Authenticate **directly in your own terminal** (never paste auth codes into chat):
   ```powershell
   colab sessions
   ```
   Open the printed Google OAuth URL, approve access, and paste the returned authorization code into your terminal prompt. The token is stored securely in Windows Credential Manager (`keyring`).

   *Note:* Existing `gcloud` ADC credentials often lack the required `https://www.googleapis.com/auth/colaboratory` scope (`401`/`403`). Running `colab sessions` uses the built-in OAuth2 flow with the right scopes automatically.

3. Confirm access & quota:
   ```powershell
   colab whoami
   colab usage
   ```

4. Always stop VMs when finished:
   ```powershell
   colab stop -s <session-name>
   colab sessions
   ```

5. Tip on Windows sandboxed environments: `colab` writes state to `~/.config/colab-cli` and contacts Google APIs, so run `colab` commands outside strict file/network sandboxes.
