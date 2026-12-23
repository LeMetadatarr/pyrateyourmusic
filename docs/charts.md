# Charts
<!-- agent-hint
covers: chart pages
source: pyrateyourmusic/charts.py, pyrateyourmusic/_parse.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: models.md
-->

`get_chart(path)` reads one chart page, and gives a list of `ReleaseStub`. The path is the part of the address after the host.

| Call | Page |
| :--- | :--- |
| `get_chart()` | `/charts/top/album/all-time/` |
| `top_albums("2023")` | `/charts/top/album/2023/` |
| `top_albums("1990s")` | `/charts/top/album/1990s/` |

The call reads no next page. The site puts the page number at the end of the path, for example `/charts/top/album/all-time/2/`: give that path for another page.

`position` is the place of the entry in the page, from 1. A field is empty when the chart does not show it. An entry without a title is left out. A page with no entry raises `PageError`.

---
[← Prev](models.md) · [Home](index.md) · [Next →](ids.md)
