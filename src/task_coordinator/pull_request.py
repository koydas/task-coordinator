"""Deterministic draft text from the pinned Git base, actual diff and verified test counts."""
import re
from collections.abc import Callable

ReadGit = Callable[[list[str]], bytes]
ROOTS = (".github/", "", "docs/")
TEMPLATE = re.compile(r"pull_request_template(?:/([^/]+))?\.(?:md|txt)", re.IGNORECASE)
GUIDES = (".github/contributing.md", "contributing.md", "docs/contributing.md", "agents.md", "claude.md")
CONVENTIONAL = re.compile(r"(feat|fix|docs|test|refactor|perf|ci|build|chore|style|revert)(?:\(([\w.-]+)\))?(!?): (.+)", re.IGNORECASE)
FIELDS = re.compile(r"\{\{\s*([a-z_-]+)\s*\}\}|<([a-z_-]+)>")
SECTIONS = {
    "summary": {"summary", "description", "goal", "what", "overview", "résumé", "objectif"},
    "changes": {"changes", "what changed", "how", "modifications", "changements"},
    "tests": {"tests", "testing", "test plan", "validation", "how tested", "vérification"},
}


def template_path(paths: list[str], kind: str, labels: set[str]) -> str | None:
    """Single templates win. Never guess among several equally applicable templates."""
    choices = {}
    paths = sorted(paths)
    for root in ROOTS:
        for path in paths:
            if not path.startswith(root):
                continue
            match = TEMPLATE.fullmatch(path[len(root):])
            if match:
                if not match[1]:
                    return path
                choices.setdefault(match[1], path)
    if kind in choices:
        return choices[kind]
    selected = [path for name, path in choices.items() if name in labels]
    if len(selected) == 1:
        return selected[0]
    for name in ("default", "pull_request_template"):
        if name in choices:
            return choices[name]
    if len(choices) > 1:
        raise ValueError("Ambiguous pull request templates")
    return next(iter(choices.values()), None)


def repository_text(read: ReadGit, base: str, kind: str, labels: set[str]) -> tuple[str, str]:
    """Read ordinary, bounded blobs only. Do not follow links or consult the candidate workspace."""
    files = {}
    for entry in read(["ls-tree", "-rlz", base]).split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            name = path.decode(errors="surrogateescape").lower()
            if name in GUIDES or any(name.startswith(root) and TEMPLATE.fullmatch(name[len(root):]) for root in ROOTS):
                if name in files:
                    raise ValueError("Ambiguous PR metadata paths")
                files[name] = meta.split()

    def blob(path: str) -> str:
        mode, _, oid, size = files[path]
        if mode not in (b"100644", b"100755") or int(size) > 60_000:
            raise ValueError("Unsafe or oversized PR metadata")
        value = read(["cat-file", "blob", oid.decode()]).decode("utf-8-sig").strip()
        if "\0" in value:
            raise ValueError("Invalid PR metadata")
        return value

    path = template_path(list(files), kind, labels)
    body = blob(path) if path else ""
    title = ""
    header = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", body, re.DOTALL)
    if header:
        line = re.search(r"(?im)^title:[ \t]*(.+)$", header[1])
        if line:
            title = line[1].strip().strip("\"'")
            body = body[header.end():].strip()
    if not title:
        directive = re.search(r"(?im)^[ \t]*<!--\s*PR title:\s*([^\n]+?)\s*-->[ \t]*$", body)
        if directive:
            title = directive[1].strip()
            body = (body[:directive.start()] + body[directive.end():]).strip()
    for guide in GUIDES:
        if title and body:
            break
        if guide not in files:
            continue
        text = blob(guide)
        if not title:
            pattern = re.search(
                r"(?im)^(?:(?:#{1,6}|[-*])[ \t]+)?(?:PR|pull request) title(?: format)?[ \t]*[:\n]\s*"
                r"(?:```[^\n]*\n)?`?([^`\n]+)", text)
            if pattern and any(key in {"subject", "issue_title", "title"} for pair in FIELDS.findall(pattern[1])
                               for key in pair):
                title = pattern[1].strip()
        if not body:
            example = re.search(
                r"(?im)^#{1,6}\s+(?:PR|pull request) (?:description|body|template)(?: template)?\s*"
                r"```(?:markdown|md)?\s*\n([\s\S]+?)^```", text)
            if example:
                body = example[1].strip()
    return title, body


def title_parts(title: str, paths: list[str], labels: set[str]) -> tuple[str, str, str, str]:
    conventional = CONVENTIONAL.fullmatch(title)
    if conventional:
        return conventional[1].lower(), conventional[2] or "", conventional[3], conventional[4]
    if all(path.lower().startswith("docs/") or path.lower().endswith((".md", ".rst")) for path in paths):
        kind = "docs"
    elif all(path.startswith(("tests/", "test/")) for path in paths):
        kind = "test"
    elif labels & {"bug", "fix"} or re.match(r"(?i)^fix(?:es)?\b", title):
        kind = "fix"
    elif labels & {"feature", "enhancement"}:
        kind = "feat"
    else:
        kind = "chore"
    milestone = re.fullmatch(r"(M\d+)(?: design)?:\s*(.+)", title, re.IGNORECASE)
    if milestone:
        return kind, milestone[1].lower(), "", milestone[2]
    return kind, "", "", title


def fill_body(template: str, values: dict[str, str]) -> str:
    """Keep repository prose and checklist state. Fill each known section once."""
    used = set()
    sections = {"summary": "Summary", "changes": "Changes", "tests": "Tests"}

    def replace(match: re.Match) -> str:
        key = match[1] or match[2]
        if key in sections:
            used.add(key)
        return values.get(key, match[0])

    # Only explicit tokens in body text. Leave arbitrary HTML elements alone.
    text = FIELDS.sub(lambda m: replace(m) if m[1] or m[2] == "issue-number" else m[0], template)
    lines = []
    populated = False
    fenced = False
    for line in text.splitlines():
        if populated and line.strip() in {"...", "- ...", "Clearly describe what this PR delivers."}:
            continue
        if line.strip():
            populated = False
        lines.append(line)
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        if not fenced and heading:
            name = re.sub(r"[^\w ]", "", heading[1]).strip().lower()
            for key, aliases in SECTIONS.items():
                if name in aliases and key not in used:
                    used.add(key)
                    populated = True
                    lines.extend(["", values[key], ""])
    body = "\n".join(lines).strip()
    for key, heading in sections.items():
        if key not in used:
            body += f"\n\n## {heading}\n\n{values[key]}"
    number = values["issue_number"]
    if not re.search(rf"(?im)\b(?:refs|closes|fixes|resolves)\s+#{number}\b", body):
        body += f"\n\nRefs #{number}."
    return body.strip() + "\n\nPrepared by Task Coordinator. Human review required."


def draft_text(read: ReadGit, issue: dict, base: str, commit: str,
               counts: tuple[int, int] | None = None) -> tuple[str, str]:
    """Build the exact title and body before any remote write."""
    delta = read(["diff", "--name-status", "--no-renames", "-z", base, commit, "--"]).split(b"\0")[:-1]
    changes = [(status.decode(), path.decode()) for status, path in zip(delta[::2], delta[1::2], strict=True)]
    if not changes:
        raise ValueError("Empty draft")
    number = str(issue["number"])
    title = " ".join(issue["title"].split())
    labels = {item["name"].lower() for item in issue["labels"]}
    paths = [path for _, path in changes]
    kind, scope, breaking, subject = title_parts(title, paths, labels)
    pattern, template = repository_text(read, base, kind, labels)
    if pattern and not any(field in {"subject", "title", "issue_title"}
                           for pair in FIELDS.findall(pattern) for field in pair):
        pattern += " <subject>"
    if not pattern:
        pattern = "<type>(<scope>)" + breaking + ": <subject> (#<issue-number>)"
    subject = re.sub(rf"\s*\(#{number}\)$", "", subject)
    values = {"type": kind, "scope": scope, "subject": subject, "title": title, "issue_title": title,
              "issue-number": number, "issue_number": number}
    if not scope:
        pattern = re.sub(r"\((?:<scope>|\{\{\s*scope\s*\}\})\)", "", pattern)
    rendered = FIELDS.sub(lambda m: values.get(m[1] or m[2], m[0]), pattern)
    rendered = " ".join(rendered.split())
    if len(rendered) > 150:
        suffix = f"… (#{number})"
        rendered = rendered[:150-len(suffix)].rstrip() + suffix
    actions = {"A": "Add", "M": "Update", "D": "Remove"}
    items = []
    for status, path in changes:
        safe = " ".join(path.split()).replace("`", "ˋ")
        items.append(f"- {actions.get(status, 'Change')} `{safe}`")
    tests = "No independent test results recorded for this patch. Check CI before merging."
    if counts is not None:
        before, after = counts
        if any(type(n) is not int or n < 1 for n in counts) or after < before:
            raise ValueError("Invalid validation counts")
        tests = (f"Independent pytest checks on the selected suites: {before} passed on the base "
                 f"(`{base[:10]}`), {after} passed on the candidate (`{commit[:10]}`).")
    # Keep untrusted issue text on one line, out of template syntax and Markdown links.
    escaped = re.sub(r"([\\`*_{}\[\]()<>!#|])", r"\\\1", title).replace("@", "@\u200b")
    values.update(summary=escaped, changes="\n".join(items), tests=tests, issue_title=escaped, title=escaped)
    body = fill_body(template, values)
    if not rendered or "\0" in rendered or len(body.encode()) > 60_000:
        raise ValueError("Invalid or oversized draft")
    return rendered, body
