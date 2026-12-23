# Quickstart
<!-- agent-hint
covers: charts, artists, releases
source: pyrateyourmusic/charts.py, pyrateyourmusic/artist.py, pyrateyourmusic/release.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: transport.md
-->

All calls on this page send requests to Rate Your Music. Set the [solver](transport.md) first.

```py
import pyrateyourmusic as rym

rym.set_delay(10.0)                      # seconds between requests, 5 at the start

rym.top_albums()                         # the chart of all time
rym.get_chart("/charts/top/album/2023/")

artist = rym.get_artist("radiohead")     # a slug, or the address of the page
print(artist.name, artist.formed, artist.genres)
rym.get_discography("radiohead")         # only the releases

release = rym.get_release("radiohead/ok-computer")
for track in release.tracklist:
    print(track.position, track.title, track.duration)
```

`get_release(rym_id, release_type="album")` takes another type, such as `"ep"`. A `ReleaseStub` has `get()`, which reads its release page.

## A release page that does not come

The site can answer a release page with status 503. `get_release` then asks the Wayback Machine for a saved copy, and reads that. The result has no mark that says it is a saved copy, so it can be old. It can also lack genres and descriptors. The warning `Live fetch blocked` goes to the log. When there is no readable copy, the call raises `RuntimeError`.

---
[← Prev](index.md) · [Home](index.md) · [Next →](transport.md)
