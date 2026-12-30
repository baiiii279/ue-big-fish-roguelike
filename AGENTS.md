## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues and use the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context domain docs use `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.

### Unreal build and runtime

Unreal builds, runtime probes, Blueprint graph inspection, UMG and audio checks: see `docs/agents/unreal.md`.

Tickets that save the same `.uasset` or `.umap` cannot run in parallel; sequence them by merge order.

## Verification gates

- PIE regression: `python Tools/r8_pie_verify.py`, `python Tools/combat_ux_verify.py`, `python Tools/bgm_verify.py`; CI definition is `.github/workflows/r8-verify.yml`.
- Material usage: `python Tools/arena_material_verify.py`.
- Cold-start performance gate: `python Tools/perf_baseline.py`. High-density regression: `python Tools/perf_density.py`. Gate arithmetic: `python Tools/perf_gate_test.py`.
- Unreal guard tests: `python Tools/ue_guard_test.py`.
- Unreal builds and verification share a machine-wide lock; use `python Tools/build_editor.py` and wait for other `UnrealEditor.exe` processes to exit. See `docs/agents/unreal.md`.
- Never push directly to `main`. Work on a branch, open a PR, and merge through GitHub. Run `powershell -ExecutionPolicy Bypass -File Tools/Install-GitHooks.ps1` once per clone to enable the local pre-push block.
