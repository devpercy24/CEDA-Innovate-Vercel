# Publish CEDA Innovate to the existing CEDA-Hackathon repository

The package adds only `portal/`, `PORTAL_SETUP.md`, this publishing guide, and `.github/workflows/ceda-portal-ci.yml`. It does not contain the team's existing README or UI/UX documentation.

## Safe Windows PowerShell workflow

1. Open the private `CEDA-Hackathon` repository in GitHub and copy the **HTTPS** clone URL from the green **Code** menu.
2. Extract this ZIP into a new temporary folder (e.g. `Downloads\CEDA_Hackathon_Branch_Ready`).
3. In PowerShell, clone the team repository into a *new* directory, using the URL you copied:

```powershell
cd "$env:USERPROFILE\Downloads"
$repoUrl = Read-Host "Paste the existing CEDA-Hackathon repository HTTPS URL"
git clone $repoUrl CEDA-Hackathon-my-branch
cd CEDA-Hackathon-my-branch
git switch -c feature/ceda-innovate-platform
```

4. Copy **only** the package contents into the repository root (the directory containing the team's own README). The commands below assume the ZIP was extracted as shown in step 2:

```powershell
$package = "$env:USERPROFILE\Downloads\CEDA_Hackathon_Branch_Ready"
Copy-Item -LiteralPath "$package\portal" -Destination "." -Recurse
Copy-Item -LiteralPath "$package\PORTAL_SETUP.md" -Destination "."
Copy-Item -LiteralPath "$package\PUBLISH_TO_GITHUB.md" -Destination "."
New-Item -ItemType Directory -Path ".github\workflows" -Force | Out-Null
Copy-Item -LiteralPath "$package\.github\workflows\ceda-portal-ci.yml" -Destination ".github\workflows\ceda-portal-ci.yml"
```

5. Check the changes and push only the new branch:

```powershell
git status --short
git add -- portal PORTAL_SETUP.md PUBLISH_TO_GITHUB.md .github/workflows/ceda-portal-ci.yml
git diff --cached --stat
git commit -m "Add CEDA Innovate FastAPI portal and setup docs"
git push -u origin feature/ceda-innovate-platform
```

6. On GitHub, select **Compare & pull request**. Base = `main`, compare = `feature/ceda-innovate-platform`. Ask the maintainer to review; do not merge without team approval.

If `git push` says **403 / permission denied**, request write access to the private repository from its owner. **Do not** force-push or reset the existing team branch.

If the feature branch already exists, use a different new branch name such as `feature/ceda-innovate-platform-v2`, and change that name in the `git push` command.

**Before committing:** Verify no `.env`, `instance/`, `private_uploads/`, database dumps, access tokens or passwords are staged. Never use `git add -f` for ignored secrets.

**Note:** Pushing code to GitHub is not public hosting of the running FastAPI/MySQL application.
