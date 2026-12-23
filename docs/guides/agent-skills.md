---
title: Load agent skills and code-mode guidance
description: Discover installed browser instructions and keep named controllers across code-mode calls.
---

# Load agent skills and code-mode guidance

The `agentbrowser.agent` module keeps named browser controllers across calls in
one Python process. The wheel carries an Agent Plugin with
Python-specific browser instructions and the pinned engine's native skills.

## Keep a controller across calls

```python
import agentbrowser.agent as browser_agent

print(browser_agent.help())
```

`browser_agent.help()` returns a short SDK workflow and the paths to the Agent Plugin resources installed with the same pyagentbrowser version.

Create a named module-owned controller when browser work spans code-mode calls:

```python
browser = browser_agent.create("research")
browser.page.open("https://example.com")
page = browser.page.observe()
print(page.origin)
print(page.text)

# In a later code-mode call
browser = browser_agent.get("research")

# After the final call
browser_agent.close("research")
```

Use `browser_agent.names()` to inspect registered controller names. Call
`browser_agent.close_all()` after a task that created several controllers.

Pass `session=agentbrowser.SessionOptions(...)` to `create()` when the task needs domain restrictions, confirmation policy, or
another session option. Duplicate names raise `ValueError`. `get()` retrieves
one open controller and `close()` releases it.

Read [Code-mode integration](/guides/code-mode) to use browser objects and
screenshot content in an existing execution host.

## Load the Python instructions

```python
plugin = browser_agent.agent_plugin()
skill = browser_agent.agent_skill()

print(plugin)
print(skill.file("SKILL.md"))
instructions = skill.body
```

The packaged `pyagentbrowser` skill uses `Browser`, `AsyncBrowser`, typed namespaces, and `browser.native` directly. These Python operations share the embedded native action service with the upstream engine.

## Discover the capability in Marimo

[Marimo](https://marimo.io/), a Python notebook environment, discovers installed
code-mode capabilities through package entry points in version 0.24.0 or later.
Install pyagentbrowser in the notebook environment, then inspect its entry:

```python
import marimo._code_mode as cm

print(cm.capabilities()["pyagentbrowser"])
```

Capability discovery exposes the Python module and its instructions. The
code-execution host supplies the application URL and forwards screenshot
content through its image channel.

## Read the embedded native instruction files

An agent skill is a Markdown instruction set with optional supporting files. The embedded native skills let an application supply version-matched upstream guidance to an agent.

```python
import agentbrowser.skills as skills

print(skills.available())
print(skills.read("core"))
```

The `core` skill teaches the engine's browser interaction workflow. `read(name)` returns its `SKILL.md` content. Other skills cover one product or task. For example, `vercel` covers protected deployments and feature flag variants, and `poppy` covers the experimental Personal Agent Protocol browser join.

### Inspect supporting parts

```python
core = skills.get("core")
print(core.description)
print(core.parts)  # ("SKILL.md", "references/commands.md", ...)
print(core.references)  # ("references/authentication.md", ..., "templates/form-automation.sh")
print(core.read("commands"))  # references/commands.md
bundle = core.markdown(full=True)
```

| Call | Result |
| --- | --- |
| `available(*, include_hidden=False)` | Sorted skill names |
| `get(name)` | One `Skill` with name, description, hidden flag, and part paths |
| `read(name, path="SKILL.md")` | One file's text |
| `Skill.read(path="SKILL.md")` | One file of that skill |
| `Skill.references` | Paths of the files directly inside `references/` and `templates/` |
| `Skill.markdown(*, full=False)` | `SKILL.md`, or every part joined under `--- path ---` headers |

`read()` takes a relative path. A reference also answers to its file name or its stem, so `core.read("commands")`, `core.read("commands.md")`, and `core.read("references/commands.md")` return the same text. A name that matches several references raises `KeyError` with the candidate paths.

The `core` skill's `SKILL.md` routes each task to one reference. Load the main file first, then load the single reference a task reaches. Use `markdown(full=True)` when the host needs the complete instruction tree as one document.

Skill files are compiled into the native extension, so reads return text without parsing or file access. Part paths reject absolute paths, traversal, empty components, and malformed relative paths. Missing skills or files raise `KeyError`.
