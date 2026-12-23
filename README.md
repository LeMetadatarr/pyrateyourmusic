# pyrateyourmusic
<!-- agent-hint
covers: what the package does, install, one example, links
source: pyrateyourmusic/__init__.py, pyrateyourmusic/transport.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: docs/index.md
-->

pyrateyourmusic reads [Rate Your Music](https://rateyourmusic.com), a music database with ratings by its users. It gives charts, artist pages with their releases, and release pages with their tracks.

## Install

Python 3.11 or later. The package is not on PyPI.

```bash
git clone https://github.com/LeMetadatarr/pyrateyourmusic
cd pyrateyourmusic
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
```

## Set the solver

The site is behind Cloudflare. Run a [FlareSolverr](https://github.com/FlareSolverr/FlareSolverr) server, and give its address.

```bash
export PYRATEYOURMUSIC_FLARESOLVERR_URL=http://localhost:8191
```

Without this variable the requests go to the site direct, and Cloudflare can block them.

## Use

This code sends requests to Rate Your Music.

```py
import pyrateyourmusic as rym

for stub in rym.top_albums("1990s")[:5]:
    print(stub.position, stub, stub.rating, stub.genres)

artist = rym.get_artist("radiohead")
print(artist.genres, artist.release_count)
```

## Without the network

The converters work on records that you make. This record is made up.

```python
from pyrateyourmusic import ReleaseStub, release_to_extra

stub = ReleaseStub(rym_id="made-up-trio/first", title="First", artist="Made Up Trio",
                   url="https://rateyourmusic.com/release/album/made-up-trio/first/",
                   year=1999, rating=3.5, primary_genres=["Post Bop"])
for key, value in release_to_extra(stub).items():
    print(key, value)
```

```text
rym_id made-up-trio/first
rym_url https://rateyourmusic.com/release/album/made-up-trio/first/
rym_title First
rym_artist Made Up Trio
rym_type album
rym_year 1999
rym_rating 3.5
rym_primary_genres ["Post Bop"]
```

## Documentation

| Page | Content |
| :--- | :--- |
| [Index](docs/index.md) | The reading order |
| [Quickstart](docs/quickstart.md) | Charts, artists, releases |
| [Transport](docs/transport.md) | Solver, pause, errors |
| [Models](docs/models.md) | The record types |
| [Charts](docs/charts.md) | Chart pages |
| [Ids](docs/ids.md) | Ids for other systems |
| [Dataset](docs/dataset.md) | Export to JSON Lines |

[`examples/`](examples/) has numbered scripts. [PROVENANCE.md](PROVENANCE.md) states the source of the data.

## Terms

You are responsible for the terms of Rate Your Music.

## Licence

Apache-2.0.
