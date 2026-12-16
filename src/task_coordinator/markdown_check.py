"""Check relative Markdown destinations in a Git tree without checking out or executing it."""
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

MARKDOWN = (".md", ".markdown")


def headings(tokens) -> set[str]:
    anchors = set()
    for index, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        text = "".join(child.content for child in tokens[index + 1].children
                       if child.type in {"text", "code_inline"})
        slug = re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")
        anchor = slug
        count = 0
        while anchor in anchors:
            count += 1
            anchor = f"{slug}-{count}"
        anchors.add(anchor)
    return anchors


def check_markdown(repo: Path, base: str, tree: str, git) -> dict | None:
    """Check added/modified documents against tracked regular files and directories only."""
    changed = git(["diff", "--name-only", "--diff-filter=AM", "--no-renames", "-z", base, tree, "--"], repo)
    docs = [path for path in changed.decode().split("\0") if path.lower().endswith(MARKDOWN)]
    if not docs:
        return None
    from markdown_it import MarkdownIt

    parser = MarkdownIt().enable(["table", "strikethrough"])
    entries = {}
    for entry in git(["ls-tree", "-trlz", tree], repo).split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            mode, _, oid, size = meta.split()
            if mode in {b"100644", b"100755", b"040000"}:
                entries[path.decode()] = (oid.decode(), size)
    anchors = {}
    remaining = 16 * 1024 * 1024

    def parse(path):
        nonlocal remaining
        oid, size = entries[path]
        if size == b"-" or int(size) > min(remaining, 1024 * 1024):
            raise ValueError("Markdown check size limit")
        remaining -= int(size)
        tokens = parser.parse(git(["cat-file", "blob", oid], repo).decode())
        anchors[path] = headings(tokens)
        return tokens

    def valid(source, link):
        dest = unquote(link.path, errors="strict")
        path = posixpath.normpath(posixpath.join(posixpath.dirname(source), dest)) if dest else source
        if path == ".":
            return not link.fragment
        if path not in entries:
            return False
        if link.fragment and path.lower().endswith(MARKDOWN):
            if path not in anchors:
                parse(path)
            return unquote(link.fragment, errors="strict") in anchors[path]
        return True

    checked = broken = 0
    for source in docs:
        for token in parse(source):
            for child in token.children or ():
                if child.type not in {"link_open", "image"}:
                    continue
                link = urlsplit(child.attrGet("href" if child.type == "link_open" else "src"))
                if link.scheme or link.netloc or link.path.startswith("/"):
                    continue
                checked += 1
                if not valid(source, link):
                    broken += 1
    return {"tree": tree, "documents": len(docs), "checked": checked, "broken": broken}
