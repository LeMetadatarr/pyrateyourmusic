"""Pages that the parsers do not know, and what the client does then.

All page text is invented.
"""
import json

import pytest
import requests

import pyrateyourmusic
from pyrateyourmusic import dataset, release, transport

UNKNOWN = {
    "nothing": "<html></html>",
    "block page": "<html><head><title>Access denied</title></head>"
                  "<body><h1>Access denied</h1></body></html>",
    "other layout": "<html><body><h1>Invented</h1>"
                    "<div class='new_entry'>Invented</div></body></html>",
}
CALLS = {
    "chart": lambda: pyrateyourmusic.get_chart(),
    "artist": lambda: pyrateyourmusic.get_artist("invented"),
    "discography": lambda: pyrateyourmusic.get_discography("invented"),
    "release": lambda: pyrateyourmusic.get_release("invented/record"),
}
HEADER = "<h1 class='artist_name_hdr'>Invented</h1>"
ROW = ("<div class='disco_release'><a class='album' "
       "href='/release/album/invented/record/'>Record</a></div>")


class _Session:
    def __init__(self, *answers):
        self.answers = list(answers)

    def get(self, url, **kwargs):
        resp = requests.Response()
        resp.status_code, body = self.answers.pop(0)
        resp._content, resp.encoding = body.encode(), "utf-8"
        return resp


@pytest.fixture
def server(monkeypatch):
    def install(*answers):
        session = _Session(*answers)
        monkeypatch.setattr(transport, "_session", session)
        return session
    monkeypatch.setattr(transport, "_min_delay", 0.0)
    return install


@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS.keys())
@pytest.mark.parametrize("page", UNKNOWN.values(), ids=UNKNOWN.keys())
def test_unknown_page_raises(server, call, page):
    server((200, page))
    with pytest.raises(pyrateyourmusic.PageError):
        call()


@pytest.mark.parametrize("body", [
    HEADER,
    HEADER + "<div id='discography'><div class='disco_release'>x</div></div>",
    HEADER + "<div id='discography'><p><a href='/release/album/a/b/'>b</a></p></div>",
], ids=["no block", "rows without links", "renamed rows"])
def test_unreadable_discography_raises(server, body):
    server((200, body))
    with pytest.raises(pyrateyourmusic.PageError):
        pyrateyourmusic.get_artist("invented")


def test_artist_without_releases_is_read(server):
    server((200, HEADER + "<div id='discography'></div>"))
    artist = pyrateyourmusic.get_artist("invented")
    assert (artist.name, artist.discography) == ("Invented", [])


@pytest.mark.parametrize("page", UNKNOWN.values(), ids=UNKNOWN.keys())
def test_export_does_not_mark_an_unknown_page_as_done(server, tmp_path, page):
    server((200, page), (200, HEADER + "<div id='discography'>" + ROW + "</div>"))
    dataset.export_artists(["invented"], out_dir=str(tmp_path))
    assert (tmp_path / "artists.done").read_text() == ""
    assert (tmp_path / "artists.jsonl").read_text() == ""
    dataset.export_artists(["invented"], out_dir=str(tmp_path))
    assert (tmp_path / "artists.done").read_text() == "invented\n"
    assert dataset.read_dataset(str(tmp_path / "artists.jsonl"))[0]["name"] == "Invented"


def test_empty_record_of_an_earlier_version_is_fetched_again(server, tmp_path):
    rows = [{"rym_id": "invented", "name": ""}, {"rym_id": "kept", "name": "Kept"}]
    (tmp_path / "artists.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (tmp_path / "artists.done").write_text("invented\nkept\n")
    server((200, HEADER + "<div id='discography'></div>"))
    dataset.export_artists(["invented", "kept"], out_dir=str(tmp_path))
    out = dataset.read_dataset(str(tmp_path / "artists.jsonl"))
    assert [(r["rym_id"], r["name"]) for r in out] == [
        ("kept", "Kept"), ("invented", "Invented")]


@pytest.mark.parametrize("answer", [(503, ""), (503, "<html>busy</html>")])
def test_status_503_takes_the_archive(server, monkeypatch, answer):
    import unblock_requests

    server(answer)
    monkeypatch.setattr(unblock_requests, "wayback_html",
                        lambda url: "<div class='album_title'>Archived</div>")
    assert pyrateyourmusic.get_release("invented/record").title == "Archived"


def test_status_503_elsewhere_stays_an_http_error(server):
    server((503, ""))
    with pytest.raises(requests.HTTPError) as error:
        pyrateyourmusic.get_chart()
    assert error.value.response.status_code == 503


def test_unknown_live_page_does_not_take_the_archive(server, monkeypatch):
    import unblock_requests

    asked = []
    server((200, "<html></html>"))
    monkeypatch.setattr(unblock_requests, "wayback_html", asked.append)
    with pytest.raises(pyrateyourmusic.PageError):
        pyrateyourmusic.get_release("invented/record")
    assert asked == []


def test_session_never_serves_an_archived_page(monkeypatch):
    monkeypatch.setattr(transport, "_session", None)
    assert transport.get_session().wayback_fallback is False


@pytest.mark.parametrize("markup,title", [
    ("Stand By Me<span class='album_artist'>By <a class='artist' href='/artist/x'>X</a></span>",
     "Stand By Me"),
    ("By the Way <div class='show-for-small album_artist_small'>By "
     "<a class='artist' href='/artist/x'>X</a></div>", "By the Way"),
    ("Side By Side By <a class='artist' href='/artist/x'>X</a>", "Side By Side"),
    ("One By One By <a class='artist' href='/artist/x'>X</a> &amp; "
     "<a class='artist' href='/artist/y'>Y</a>", "One By One"),
])
def test_title_keeps_the_word_by(server, markup, title):
    server((200, f"<div class='album_title'>{markup}</div>"))
    record = pyrateyourmusic.get_release("x/record")
    assert (record.title, record.artist) == (title, "X")


@pytest.fixture
def exports(monkeypatch):
    """Record the delay that is in force at each fetch of an export."""
    seen = []
    artist = pyrateyourmusic.Artist(rym_id="x", name="X", url="u")
    monkeypatch.setattr(dataset, "get_chart",
                        lambda path: seen.append(transport._min_delay) or [])
    monkeypatch.setattr(dataset, "get_artist",
                        lambda slug: seen.append(transport._min_delay) or artist)
    monkeypatch.setattr(transport, "_min_delay", 7.0)
    return seen


def test_export_keeps_the_delay_of_the_caller(exports, tmp_path):
    dataset.export_chart(out_dir=str(tmp_path))
    dataset.export_artists(["x"], out_dir=str(tmp_path))
    assert exports == [7.0, 7.0]
    assert transport._min_delay == 7.0


def test_export_delay_argument_holds_for_that_export_only(exports, tmp_path):
    dataset.export_chart(out_dir=str(tmp_path), delay=9.0)
    dataset.export_artists(["x"], out_dir=str(tmp_path), delay=8.0)
    assert exports == [9.0, 8.0]
    assert transport._min_delay == 7.0
