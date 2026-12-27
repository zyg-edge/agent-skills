# Commit Format

Read this before the first commit in a project with no saved format, and when a commit message is refused.

## The section in STATE.md

`## Commits` in `.specs/STATE.md` exists only for a repo whose format is not Conventional Commits. One value per line, each in backticks:

```markdown
## Commits

**Commit format**: `[A-Z][A-Z0-9]*-\d+: .+`
**Accepts**: `ABC-12: Add a login page`
**Refuses**: `Add a login page`
**Source**: `AGENTS.md`
```

- **Commit format** is a Python regular expression that the whole header has to match.
- **Accepts** is a real commit message of the project, copied from the history; at least one. When no commit uses the format yet, take the example the repo's docs give, and replace it with a real one once there is one. **Refuses** is a message the project does not take. Repeat a line for each example. The check fails when the format and an example disagree.
- **Source** is where the repo says so: a file, a hook, a CI check or the commit history.

`check_commit.py` holds every header to the format, and still refuses a weakened test.

## Save it, once per project

When `## Commits` already holds a format, in this working copy or in the main one, use it and save nothing. Otherwise look in `AGENTS.md`, `CONTRIBUTING.md`, the commit hooks and the CI checks, then in the last commits on the main branch.

- **Conventional Commits, or no format named:** leave the section out. `check_commit.py` then holds the message to Conventional Commits.
- **Another format:** write the section.
- **Which copy, for a first save:** run `git check-ignore -q .specs/STATE.md`. Exit 0 means git ignores it: save in the project's main working copy, which `check_commit.py` reads from every worktree whose own `STATE.md` has no format. Exit 1 means the repo shares it: save in this working copy, and the first commit of the feature carries it.

The main copy is shared by every worktree: read it again right before you write, and change nothing outside this section.

## Learn from a refused message

When `check_commit.py`, a hook of the project or its CI refuses a message, first find out which is wrong, the message or the saved format:

1. **Look for evidence:** the project's docs, its commit history, or its own check. Without evidence, ask the user; never change the format only to let your message through.
2. **The message is wrong:** rewrite it, and leave the format alone.
3. **The saved format is wrong:** correct it, and save the message beside it so the mistake does not come back: under `**Accepts**:` when the project takes it, under `**Refuses**:` when the project refuses it. Then run `check_commit.py` again.
4. **Write to the file the check read.** A refusal names it. After a refusal by the project's own check, it is this working copy's `.specs/STATE.md` when that one holds a format, otherwise the main working copy's. When no copy holds a format yet, it is a first save.

## Optional: check every commit with a git hook

A `commit-msg` hook runs the same check whoever makes the commit. Skip it when the project manages hooks its own way. From the repo root, once, with `<skill-dir>` resolved:

```bash
printf '#!/bin/sh\nexec python3 "<skill-dir>/scripts/check_commit.py" "$1"\n' > .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg
```

On Windows, from PowerShell (Git for Windows runs the hook with its own shell):

```powershell
Set-Content .git/hooks/commit-msg -NoNewline -Encoding ascii -Value "#!/bin/sh`nexec python `"<skill-dir>/scripts/check_commit.py`" `"`$1`"`n"
```
