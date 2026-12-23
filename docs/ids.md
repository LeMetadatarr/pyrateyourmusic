# Ids
<!-- agent-hint
covers: rym_id and external ids
source: pyrateyourmusic/ids.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: models.md
-->

The `rym_id` of a release is `<artist>/<title>`, such as `radiohead/ok-computer`. The `rym_id` of an artist is its slug, such as `radiohead`.

`release_to_extra(release)` takes a `Release` or a `ReleaseStub`. `artist_to_extra(artist)` takes an `Artist`. Each gives a flat dict of text. A list is a JSON array in that text. An empty value has no key.

| Function | Keys |
| :--- | :--- |
| `release_to_extra` | `rym_id`, `rym_url`, `rym_title`, `rym_artist`, `rym_artist_id`, `rym_type`, `rym_year`, `rym_date`, `rym_rating`, `rym_n_ratings`, `rym_n_reviews`, `rym_primary_genres`, `rym_secondary_genres`, `rym_descriptors`, `rym_cover` |
| `artist_to_extra` | `rym_artist_id`, `rym_artist_url`, `rym_artist_name`, `rym_formed`, `rym_located`, `rym_genres`, `rym_aliases`, `rym_members`, `rym_related` |

The [README](../README.md) has an example.

---
[← Prev](charts.md) · [Home](index.md) · [Next →](dataset.md)
