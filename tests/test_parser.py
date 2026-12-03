"""Tests for OpenProject HTML parsers."""

from __future__ import annotations

from op_wiki.parser import (
    extract_csrf_token,
    extract_form,
    parse_history,
    parse_search_results,
    parse_toc,
)


def test_extract_csrf_token_from_meta() -> None:
    html = '<html><head><meta name="csrf-token" content="tok-xyz" /></head></html>'
    assert extract_csrf_token(html) == "tok-xyz"


def test_extract_form() -> None:
    html = """
    <form action="/projects/demo/wiki/wiki" method="post">
      <input type="hidden" name="_method" value="patch" />
      <input type="hidden" name="authenticity_token" value="csrf-123" />
      <input type="text" name="page[title]" value="Wiki" />
      <textarea name="content[text]">Hello</textarea>
    </form>
    """
    form = extract_form(html, action_hint="/wiki")
    assert form is not None
    assert form.method == "PATCH"
    assert form.fields["authenticity_token"] == "csrf-123"
    assert form.fields["page[title]"] == "Wiki"
    assert form.fields["content[text]"] == "Hello"


def test_parse_toc() -> None:
    html = """
    <main>
      <ul class="pages-hierarchy">
        <li><a href="/projects/demo/wiki/wiki">Wiki</a>
          <ul>
            <li><a href="/projects/demo/wiki/sprint-notes">Sprint Notes</a></li>
          </ul>
        </li>
      </ul>
    </main>
    """
    items = parse_toc(html)
    assert [i["slug"] for i in items] == ["wiki", "sprint-notes"]
    assert [i["depth"] for i in items] == [0, 1]


def test_parse_history() -> None:
    html = """
    <main>
      <table class="wiki-page-versions">
        <tbody>
          <tr>
            <td><a href="/projects/demo/wiki/wiki?version=2">2</a></td>
            <td></td>
            <td></td>
            <td>2026-12-03 20:00</td>
            <td>yao</td>
            <td>Updated sprint notes</td>
          </tr>
        </tbody>
      </table>
    </main>
    """
    rows = parse_history(html)
    assert len(rows) == 1
    assert rows[0]["version"] == 2
    assert rows[0]["author"] == "yao"
    assert rows[0]["comment"] == "Updated sprint notes"


def test_parse_search_results() -> None:
    html = """
    <div id="search-results">
      <dt><a href="/projects/demo/wiki/sprint-notes">Sprint Notes</a></dt>
      <dd>Planning details here</dd>
    </div>
    """
    res = parse_search_results(html)
    assert len(res) == 1
    assert res[0]["slug"] == "sprint-notes"
    assert res[0]["snippet"] == "Planning details here"
