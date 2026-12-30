#!/usr/bin/env python3
"""Builds public/index.html from projects.json. Needs only Python: python3 build.py"""

import hashlib
import json
import re
from html import escape
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent
PEG = '<svg class="peg" viewBox="0 0 34 82" aria-hidden="true"><use href="#peg"/></svg>'
NEEDED = ("slug", "name", "url", "kind", "background", "text")


def own(project: dict, part: str) -> str | None:
    """A hand-made card or scene for this project, when there is one."""
    file = ROOT / f"src/projects/{project['slug']}.{part}.html"
    return file.read_text().rstrip() if file.exists() else None


def check(projects: list[dict]) -> None:
    for p in projects:
        needed = NEEDED if own(p, "scene") else (*NEEDED, "summary", "image")
        if missing := [k for k in needed if not p.get(k)]:
            raise SystemExit(f"{p.get('slug', 'A project')} is missing: {', '.join(missing)}")
        if not re.fullmatch(r"[a-z0-9-]+", p["slug"]):
            raise SystemExit(f"slug must be lowercase letters, digits and dashes: {p['slug']}")
        if p.get("image") and not (ROOT / "public" / p["image"].lstrip("/")).is_file():
            raise SystemExit(f"{p['slug']}: public{p['image']} does not exist")
    if len({p["slug"] for p in projects}) != len(projects):
        raise SystemExit("two projects share a slug")


def card(p: dict) -> str:
    e = {k: escape(str(v)) for k, v in p.items()}
    inside = own(p, "card")
    if inside is None:
        inside = f'<b class="card-name">{e["name"]}</b>\n<img class="card-photo" src="{e["image"]}" alt="">'
    return f"""      <a class="hang card" href="{e["url"]}" data-hang style="--bg:{e["background"]};--fg:{e["text"]}">
        {PEG}
        <span class="card-in">
{inside}
<span class="go">Open {e["name"]}</span>
        </span>
      </a>"""


def scene(p: dict) -> str:
    if html := own(p, "scene"):
        return html
    e = {k: escape(str(v)) for k, v in p.items()}
    return f"""  <section class="scene plain" id="{e["slug"]}" data-line style="--bg:{e["background"]};--fg:{e["text"]}">
    <svg class="rope" aria-hidden="true"><path/></svg>
    <a class="hang shot" href="{e["url"]}" tabindex="-1" aria-hidden="true" data-shot>{PEG}<img src="{e["image"]}" alt="" loading="lazy"></a>
    <div class="copy">
      <h2>{e["name"]}</h2>
      <p>{e["summary"]}</p>
      <a class="button" href="{e["url"]}">Open {e["name"]}</a>
    </div>
  </section>"""


def door(p: dict) -> str:
    return f'    <a href="{escape(p["url"])}"><span>{escape(p["name"])}</span><small>{escape(p["kind"])}</small></a>'


def main() -> None:
    projects = json.loads((ROOT / "projects.json").read_text())
    check(projects)
    files = b"".join((ROOT / "public" / f).read_bytes() for f in ("home.css", "home.js"))
    page = Template((ROOT / "src/page.html").read_text()).substitute(
        names=escape(", ".join(p["name"] for p in projects)),
        version=hashlib.sha256(files).hexdigest()[:10],
        logo=(ROOT / "src/logo.svg").read_text().strip(),
        cards="\n".join(map(card, projects)),
        scenes="\n\n".join(map(scene, projects)),
        doors="\n".join(map(door, projects)),
    )
    (ROOT / "public/index.html").write_text(page)
    print(f"public/index.html: {len(projects)} projects")


if __name__ == "__main__":
    main()
