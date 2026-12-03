"""Tests for OpenProjectWikiClient cross-project listing."""

from __future__ import annotations

from pytest_httpx import HTTPXMock

from op_wiki.client import OpenProjectWikiClient


def test_list_all_pages_aggregates_projects_and_skips_404(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url="https://op.example.com/api/v3/projects?offset=1&pageSize=100",
        json={
            "total": 3,
            "_embedded": {
                "elements": [
                    {"identifier": "alpha", "name": "Alpha Project"},
                    {"identifier": "no-wiki", "name": "No Wiki"},
                    {"identifier": "beta", "name": "Beta Project"},
                ]
            },
        },
    )
    httpx_mock.add_response(
        url="https://op.example.com/projects/alpha/wiki/wiki/toc",
        text="""
        <ul class="pages-hierarchy">
          <li><a href="/projects/alpha/wiki/wiki">Wiki</a>
            <ul><li><a href="/projects/alpha/wiki/release-1">Release 1</a></li></ul>
          </li>
        </ul>
        """,
    )
    httpx_mock.add_response(
        url="https://op.example.com/projects/no-wiki/wiki/wiki/toc",
        status_code=404,
    )
    httpx_mock.add_response(
        url="https://op.example.com/projects/beta/wiki/wiki/toc",
        text='<ul class="pages-hierarchy"><li><a href="/projects/beta/wiki/home">Home</a></li></ul>',
    )

    with OpenProjectWikiClient("https://op.example.com", []) as client:
        pages = client.list_all_pages()

    assert pages == [
        {
            "project": "alpha",
            "project_name": "Alpha Project",
            "title": "Wiki",
            "slug": "wiki",
            "depth": 0,
            "href": "/projects/alpha/wiki/wiki",
        },
        {
            "project": "alpha",
            "project_name": "Alpha Project",
            "title": "Release 1",
            "slug": "release-1",
            "depth": 1,
            "href": "/projects/alpha/wiki/release-1",
        },
        {
            "project": "beta",
            "project_name": "Beta Project",
            "title": "Home",
            "slug": "home",
            "depth": 0,
            "href": "/projects/beta/wiki/home",
        },
    ]
