Don't narrate. Call tools back to back. If a shell command fails in PowerShell, retry via cmd /c with output redirected to a file and read the file. Reply only when done or blocked. No git, no commit.

Goal: clear the pip-audit findings without breaking anything.

Baseline pip-audit (2026-12-21): 95 known vulnerabilities in 3 packages:
- filelock 4.1.0 (fix 4.3.0)
- pillow 12.3.0 (fix 13.0.0)
- setuptools 65.5.0 (fix 84.1.0)

1. Record the baseline: run the full suite once (python -m pytest tests -q) and save the pass/fail counts. Run pip freeze > pre_upgrade_freeze.txt so we can roll back.
2. Find who uses each package: pip show filelock pillow setuptools (check "Required-by"), and grep the repo for "import PIL", "from PIL", and "filelock". Report whether each one is a direct or transitive dependency.
3. Upgrade one package at a time, running the full suite after each:
   a. python -m pip install --upgrade "setuptools>=84.1.0"
   b. python -m pip install --upgrade "filelock>=4.3.0"
   c. python -m pip install --upgrade "pillow>=13.0.0"
   If a suite run regresses, or pip reports a dependency conflict, roll that package back to the version in pre_upgrade_freeze.txt. Don't weaken tests. If the break comes from our own code (for example removed Pillow APIs), fix our code instead.
4. Run python -m pip check and fix or report any conflicts.
5. Update the pins in requirements.txt and requirements-dev.txt for the packages you upgraded. Only add pins for packages that are direct dependencies.
6. Re-run pip-audit. Confirm that the 95 findings are gone. List anything that remains or any package you had to roll back, with the reason.
7. Smoke-check Pillow: import it, then run whichever HUD, screenshot, or face-recognition code path uses it (FaceFetch included, if it's in this repo) using a test image, and report whether it works.
8. Run the full suite 3 times. Update docs/WORK_LOG.md and SUNDAY_UPGRADE_PACK/14_PROGRESS_TRACKER.md with the results.

Final message: suite counts before and after, packages upgraded (old to new), packages rolled back, pip-audit result, files changed (names only), blockers.
