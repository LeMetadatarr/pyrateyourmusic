# Models
<!-- agent-hint
covers: record types and their fields
source: pyrateyourmusic/models.py, pyrateyourmusic/_parse.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: quickstart.md
-->

All records are dataclasses with the property `as_dict`. A field that the page does not have is empty or `None`.

## `ReleaseStub`

A release in a chart or in the list of an artist.

| Field | Content |
| :--- | :--- |
| `rym_id` | `<artist>/<title>` from the address |
| `title`, `artist` | as the page gives them |
| `artist_id` | the slug of the first artist |
| `url`, `release_type`, `cover_url` | address, type, picture |
| `year`, `date` | year as a number, date as text |
| `rating`, `n_ratings`, `n_reviews` | the mean rating and the counts |
| `primary_genres`, `secondary_genres`, `descriptors` | lists of text |
| `position` | the place in a chart, `None` in the list of an artist |

`genres` gives the primary and then the secondary genres, each one time. The list of an artist gives no genres and no descriptors.

## `Release`

A release page. It has the fields of `ReleaseStub` without `position`, and `tracklist`, a list of `Track`. `track_count` is its length. Its `n_reviews` is always `None`.

`Track` has `position`, `title` and `duration`, all text.

## `Artist`

| Field | Content |
| :--- | :--- |
| `rym_id`, `name`, `url` | slug, name, address |
| `formed`, `located`, `notes` | text |
| `members`, `aliases`, `genres`, `related` | lists of text |
| `discography` | list of `ReleaseStub` |

`release_count` is the length of `discography`.

---
[← Prev](transport.md) · [Home](index.md) · [Next →](charts.md)
