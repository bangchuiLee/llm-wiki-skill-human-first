# Public Release Checklist

1. Confirm every file is original work or has a documented compatible license.
2. Keep `LICENSE`, `THIRD_PARTY_NOTICES.md`, and all third-party license texts unchanged.
3. Review `git status --ignored` and `git diff --cached` before every push.
4. Confirm no vault content, external source file, browser capture, profile, cache, credential, URL with private parameters, or personal path is staged.
5. Run the tests:

   ```powershell
   python -m unittest discover -s scripts/tests -v
   ```

   Use a verified existing Python environment with pypdf and reportlab for PDF fixtures. Put TEMP/TMP/TMPDIR in an isolated project test directory. Do not install a second environment merely because the default Python lacks these packages.

6. Run source-registry validation and read-only links in a Bash-compatible shell:

   ```bash
   bash scripts/source-registry.sh validate
   node scripts/check-links.js <synthetic-test-vault> --strict --json
   ```

7. Publish the repository as `llm-wiki` with the MIT license for original material only. Do not describe optional upstream adapters as bundled dependencies.
