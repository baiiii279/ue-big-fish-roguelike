## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues and use the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context domain docs use `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.

## Verification gates

- R8 PIE regression: `python Tools/r8_pie_verify.py`; CI definition is `.github/workflows/r8-verify.yml`.
- Difficulty and feel require a normal-speed human playtest per `docs/qa/playtest-gate.md`, even when automated checks pass.
- Never push directly to `main`. Work on a branch, open a PR, and merge through GitHub. Run `powershell -ExecutionPolicy Bypass -File Tools/Install-GitHooks.ps1` once per clone to enable the local pre-push block.
