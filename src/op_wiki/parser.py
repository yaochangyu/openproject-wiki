"""HTML parsers for OpenProject Wiki pages, TOC, history, search, and forms."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup, Tag


@dataclass
class FormSpec:
    """Extracted HTML form metadata and hidden fields."""

    action: str
    method: str
    fields: dict[str, str]


def extract_csrf_token(html: str) -> str | None:
    """Extract Rails CSRF token from meta tag or hidden input."""
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.find("meta", attrs={"name": "csrf-token"})
    if meta and meta.get("content"):
        return str(meta["content"])
    hidden = soup.find("input", attrs={"name": "authenticity_token"})
    if hidden and hidden.get("value"):
        return str(hidden["value"])
    return None


def extract_form(html: str, action_hint: str | None = None) -> FormSpec | None:
    """Find the primary Rails form (optionally matching action_hint) and extract its fields."""
    soup = BeautifulSoup(html, "html.parser")
    forms = soup.find_all("form")
    target: Tag | None = None
    for form in forms:
        action = str(form.get("action") or "")
        if action_hint and action_hint not in action:
            continue
        if form.find("input", attrs={"name": "authenticity_token"}) or action_hint:
            target = form
            break
    if target is None and forms:
        target = forms[0]
    if target is None:
        return None

    fields: dict[str, str] = {}
    for inp in target.find_all(["input", "textarea", "select"]):
        name = inp.get("name")
        if not name:
            continue
        name_str = str(name)
        if inp.name == "textarea":
            fields[name_str] = inp.get_text() or ""
        elif inp.name == "select":
            selected = inp.find("option", selected=True) or inp.find("option")
            fields[name_str] = str(selected.get("value") or "") if selected else ""
        else:
            inp_type = str(inp.get("type") or "text").lower()
            if inp_type in ("submit", "button", "image", "reset"):
                continue
            if inp_type == "checkbox":
                if inp.has_attr("checked"):
                    fields[name_str] = str(inp.get("value") or "1")
                continue
            fields[name_str] = str(inp.get("value") or "")

    method = str(fields.get("_method") or target.get("method") or "post").upper()
    return FormSpec(
        action=str(target.get("action") or ""),
        method=method,
        fields=fields,
    )


def _slug_from_href(href: str) -> str | None:
    path = urlparse(href).path
    match = re.search(r"/wiki/([^/?#]+)$", path)
    if match:
        return match.group(1)
    return None


def parse_toc(html: str) -> list[dict[str, Any]]:
    """Parse OpenProject wiki TOC page into a flat list with depth."""
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one("ul.pages-hierarchy") or soup.select_one("main ul")
    if root is None:
        return []

    items: list[dict[str, Any]] = []

    def walk(ul: Tag, depth: int) -> None:
        for li in ul.find_all("li", recursive=False):
            link = li.find("a", href=True)
            if link:
                href = str(link["href"])
                slug = _slug_from_href(href)
                if slug and slug not in ("toc", "new"):
                    items.append(
                        {
                            "title": link.get_text(strip=True),
                            "slug": slug,
                            "depth": depth,
                            "href": href,
                        }
                    )
            for child_ul in li.find_all("ul", recursive=False):
                walk(child_ul, depth + 1)

    walk(root, 0)
    return items


def parse_history(html: str) -> list[dict[str, Any]]:
    """Parse OpenProject wiki page history table."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.wiki-page-versions") or soup.select_one("main table")
    if table is None:
        return []

    versions: list[dict[str, Any]] = []
    tbody = table.find("tbody") or table
    for tr in tbody.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if not cells:
            continue
        ver_link = tr.find("a", href=re.compile(r"version=\d+"))
        version_num = None
        if ver_link:
            m = re.search(r"version=(\d+)", str(ver_link["href"]))
            if m:
                version_num = int(m.group(1))
        if version_num is None and cells[0].isdigit():
            version_num = int(cells[0])

        versions.append(
            {
                "version": version_num,
                "updated_at": cells[3] if len(cells) > 3 else (cells[1] if len(cells) > 1 else ""),
                "author": cells[4] if len(cells) > 4 else (cells[2] if len(cells) > 2 else ""),
                "comment": cells[5] if len(cells) > 5 else "",
                "raw_cells": cells,
            }
        )
    return versions


def parse_search_results(html: str) -> list[dict[str, Any]]:
    """Parse OpenProject search results for wiki pages."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    containers = soup.select("#search-results dt, .search-results dt, main dt, main li")
    for node in containers:
        link = node.find("a", href=re.compile(r"/wiki/"))
        if not link:
            continue
        href = str(link["href"])
        slug = _slug_from_href(href)
        if not slug or slug in seen_slugs:
            continue
        seen_slugs.add(slug)

        snippet = ""
        if node.name == "dt":
            dd = node.find_next_sibling("dd")
            if dd:
                snippet = dd.get_text(" ", strip=True)
        else:
            snippet = node.get_text(" ", strip=True)

        results.append(
            {
                "title": link.get_text(strip=True),
                "slug": slug,
                "href": href,
                "snippet": snippet,
            }
        )
    return results


def parse_wiki_text_fallback(html: str) -> str:
    """Fallback text extraction when .markdown export is unavailable."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(".wiki-content") or soup.select_one("main")
    if content is None:
        return ""
    return content.get_text("\n", strip=True)
