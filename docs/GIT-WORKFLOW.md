# Committing ClipPilot to Git

The package contains a clean source tree, documentation, synthetic demo and
tests. No user's uploaded video, personal export, payment information, model
cache, virtual environment, commercial listing draft, or credentials are
included. No remote repository or commit identity has been configured here.

Keep your repository **private** for now. ClipPilot is a working name that has
not been cleared for public commercial use, and the project license is pending.
Use your own legitimate Git identity, with a provider-approved private/noreply
email if desired. Verify what a recipient can see before making it public.

## Option A — you already have a GitLab repository with a master branch

If you have already cloned that repository in IntelliJ, do **not** run
`git init` in it again. Open its directory in PowerShell.

If you have not cloned it:

```powershell
git clone -b master <your-private-gitlab-repository-url>
cd <cloned-repository-folder>
```

Copy the **contents** of the supplied `ClipPilot` folder (including root
dotfiles such as `.gitignore`) into your cloned working tree. Avoid overwriting
unrelated files. Do not copy a `.git` directory; retain the existing remote and
history. Then run:

```powershell
git status
git remote -v
git branch --show-current
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
git add .
git diff --cached --stat
git diff --cached --name-only
git commit -m "feat: add ClipPilot local speech and visual clip generation"
```

If you explicitly want to publish the reviewed commit to the private remote,
and your current branch is `master`:

```powershell
git push origin master
```

Use the actual checked-out branch instead if it is different. If a push is
rejected because the remote has new work, fetch and integrate it normally.
Do not use force-push as a shortcut.

## Option B — start a new Git repository

Extract the package and open the inner `ClipPilot` folder in PowerShell
(the directory containing `app.py`).

```powershell
git init -b main
git status
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
git add .
git diff --cached --stat
git diff --cached --name-only
git commit -m "feat: add ClipPilot v0.3.0 local video clip generator"
```

If Git asks for username/email, configure your chosen Git identity locally
for this project. Do not add passwords or access tokens to the repository.
Create a private remote repository in your chosen provider, preferably empty
if you already initialized locally. If you later decide to publish:

```powershell
git remote add origin <your-private-repository-url>
git remote -v
git push -u origin main
```

If a remote already contains history, use Option A rather than blindly
overwriting it. Remote publication is your decision; this package does not
perform a push.

## IntelliJ workflow

1. Open the extracted directory or your existing cloned project.
2. If it is not already a Git repository, use VCS → Enable Version Control
   Integration → Git, or run `git init -b main` in its terminal.
3. Check the Commit tab and verify only source, README, docs, tests, config,
   launchers and the bundled synthetic demo are selected.
4. Run the tests, enter a meaningful commit message and commit.
5. Push only after reviewing the private remote and branch.

## Pre-commit checklist

- [ ] Python tests pass; local FFmpeg/ffprobe commands work.
- [ ] You are in the correct Git root and on the intended branch.
- [ ] Only expected source and docs are staged.
- [ ] No private videos, exported clips, transcripts from personal recordings,
      environment variables, API keys, model files, ZIP releases, or virtual environments.
- [ ] Review the included original synthetic demo and synthetic fixtures.
- [ ] Keep the repo private and do not add an unapproved open-source license.
- [ ] If using GitLab, the optional `.gitlab-ci.yml` runs lightweight unit tests
      after a push, subject to your repository's pipeline configuration.

Useful checks:

```powershell
git status --short
git diff --cached --name-only
git diff --cached --stat
git check-ignore -v exports/clip-01.mp4 .venv/Lib/site-packages
git log -1 --oneline
```

These commands do not configure a remote or send data until you explicitly
invoke `git push`.
