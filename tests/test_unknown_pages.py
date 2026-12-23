"""Pages that the parsers do not know, and what the client does then.

All page text is invented.
"""
import json
import os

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
    with pytest.raises(RuntimeError, match="no artist could be read"):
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


@pytest.mark.parametrize("credit", [
    "By {x} feat. {y}", "By {x} and {y}", "By X feat. {y}", "By {x} and Y",
    "By {x} feat. Y",
])
def test_loose_credit_is_not_part_of_the_title(server, credit):
    link = "<a class='artist' href='/artist/{0}'>{1}</a>"
    credit = credit.format(x=link.format("x", "X"), y=link.format("y", "Y"))
    server((200, f"<div class='album_title'>Stand By Me {credit}</div>"))
    assert pyrateyourmusic.get_release("x/record").title == "Stand By Me"


def test_a_title_without_a_credit_keeps_its_by(server):
    server((200, "<div class='album_title'>Stand By Me</div>"))
    assert pyrateyourmusic.get_release("x/record").title == "Stand By Me"


def _artist(slug):
    stubs = [pyrateyourmusic.ReleaseStub(
        rym_id=f"{slug}/{n}", title=f"T{n}", artist=slug, url="u", artist_id=slug)
        for n in (1, 2, 3)]
    return pyrateyourmusic.Artist(rym_id=slug, name=slug, url="u", discography=stubs)


def _state(out):
    ids = {}
    for name in ("artists", "releases"):
        rows = dataset.read_dataset(str(out / f"{name}.jsonl"))
        ids[name] = sorted(r["rym_id"] for r in rows)
        ids[name + " done"] = sorted((out / f"{name}.done").read_text().split())
    return ids


WHOLE = {
    "artists": ["a", "b"],
    "artists done": ["a", "b"],
    "releases": ["a/1", "a/2", "a/3", "b/1", "b/2", "b/3"],
    "releases done": ["a/1", "a/2", "a/3", "b/1", "b/2", "b/3"],
}


def _stopped_export(out, at, share):
    """Export in a child process that dies at write ``at``, after ``share`` of it.
    Returns whether the child reached that write."""
    child = os.fork()
    if not child:
        writes = []

        class File:
            def __init__(self, fh):
                self.fh = fh

            def write(self, text):
                writes.append(1)
                if len(writes) == at:
                    self.fh.write(text[:int(len(text) * share)])
                    self.fh.flush()
                    os._exit(3)
                self.fh.write(text)

            def __getattr__(self, name):
                return getattr(self.fh, name)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.fh.close()

        dataset.open = lambda *args, **kwargs: File(open(*args, **kwargs))
        try:
            dataset.export_artists(["a", "b"], out_dir=str(out))
        finally:
            os._exit(0)
    return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) == 3


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
@pytest.mark.parametrize("share", [0, 0.5, 0.99, 1], ids=["none", "half", "no newline", "all"])
def test_a_stop_at_any_write_loses_and_doubles_nothing(monkeypatch, tmp_path, share):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    at = 1
    while True:
        out = tmp_path / str(at)
        if not _stopped_export(out, at, share):
            break
        dataset.export_artists(["a", "b"], out_dir=str(out))
        assert _state(out) == WHOLE, f"stop at write {at}"
        at += 1
    assert at == 19


def test_broken_line_in_the_middle_is_named(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    (tmp_path / "artists.jsonl").write_text('{"rym_id": "a", "name": "a"}\n{"rym_id\n\n')
    with pytest.raises(ValueError, match=r"artists\.jsonl: line 2 "):
        dataset.export_artists(["a"], out_dir=str(tmp_path))


def test_untitled_release_reopens_its_artist(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    path = tmp_path / "releases.jsonl"
    path.write_text(path.read_text().replace('"title": "T2"', '"title": ""', 1))
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    assert _state(tmp_path) == WHOLE
    assert all(r["title"] for r in dataset.read_dataset(str(path)))


def test_untitled_release_stays_when_its_artist_is_not_asked(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    path = tmp_path / "releases.jsonl"
    path.write_text(path.read_text().replace('"title": "T2"', '"title": ""', 1))
    before = path.read_text()
    dataset.export_artists(["b"], out_dir=str(tmp_path))
    assert path.read_text() == before


def test_chart_replaces_only_the_untitled_rows_that_it_lists(monkeypatch, tmp_path):
    stubs = _artist("a").discography[:1]
    monkeypatch.setattr(dataset, "get_chart", lambda path: stubs)
    rows = [{"rym_id": "a/1", "title": ""}, {"rym_id": "z/9", "title": ""}]
    (tmp_path / "releases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (tmp_path / "releases.done").write_text("a/1\nz/9\n")
    dataset.export_chart(out_dir=str(tmp_path))
    out = dataset.read_dataset(str(tmp_path / "releases.jsonl"))
    assert [(r["rym_id"], r["title"]) for r in out] == [("z/9", ""), ("a/1", "T1")]


def _blocked(slug):
    raise RuntimeError("blocked")


def test_a_blocked_full_run_keeps_the_artist_rows(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    slugs = ["a", "b", "c"]
    dataset.export_artists(slugs, out_dir=str(tmp_path), with_discography_releases=False)
    before = (tmp_path / "artists.jsonl").read_text()
    monkeypatch.setattr(dataset, "get_artist", _blocked)
    with pytest.raises(RuntimeError, match="no artist could be read"):
        dataset.export_artists(slugs, out_dir=str(tmp_path))
    assert (tmp_path / "artists.jsonl").read_text() == before


@pytest.mark.parametrize("stop", [KeyboardInterrupt, OSError])
def test_a_stop_while_artists_are_fetched_again_keeps_their_rows(monkeypatch, tmp_path, stop):
    """An artist row without a name, one release without a title and one release
    without a row: each is fetched again, and each step of that may stop."""
    monkeypatch.setattr(dataset, "get_artist", _artist)
    steps = [(dataset, "_append"), (dataset.os, "replace"), (dataset, "_mark_untitled"),
             (dataset.os, "fsync")]
    at = 0
    while True:
        at += 1
        out = tmp_path / str(at)
        dataset.export_artists(["a", "b"], out_dir=str(out))
        releases, artists = out / "releases.jsonl", out / "artists.jsonl"
        lines = releases.read_text().replace('"title": "T2"', '"title": ""', 1).splitlines(True)
        releases.write_text("".join(lines[:-1]))
        artists.write_text(artists.read_text().replace('"name": "a"', '"name": ""'))
        old = _state(out)
        calls = []

        def stopping(real):
            def call(*args):
                calls.append(1)
                if len(calls) == at:
                    raise stop
                return real(*args)
            return call

        with monkeypatch.context() as patch:
            for owner, name in steps:
                patch.setattr(owner, name, stopping(getattr(owner, name)))
            try:
                dataset.export_artists(["a", "b"], out_dir=str(out))
            except stop:
                pass
        now = {name: [r["rym_id"] for r in dataset.read_dataset(str(out / f"{name}.jsonl"))]
               for name in ("artists", "releases")}
        for name, ids in now.items():
            assert len(ids) == len(set(ids)), (at, name)
            assert set(old[name]) <= set(ids), (at, name)
        dataset.export_artists(["a", "b"], out_dir=str(out))
        assert _state(out) == WHOLE, at
        assert all(r["title"] for r in dataset.read_dataset(str(releases))), at
        assert all(r["name"] for r in dataset.read_dataset(str(artists))), at
        if len(calls) < at:
            break
    assert at > 8


@pytest.mark.parametrize("keep", ["half a row", "no id", "nothing", "zeros"])
def test_a_lost_last_row_is_fetched_again(monkeypatch, tmp_path, keep):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    for name in ("artists", "releases"):
        path = tmp_path / f"{name}.jsonl"
        *head, last = path.read_bytes().splitlines(keepends=True)
        tail = {"half a row": last[:len(last) // 2], "no id": last[:5],
                "nothing": b"", "zeros": bytes(20)}[keep]
        path.write_bytes(b"".join(head) + tail)
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    assert _state(tmp_path) == WHOLE


@pytest.mark.parametrize("name", ["artists", "releases"])
def test_a_lost_row_of_either_file_is_fetched_again(monkeypatch, tmp_path, name):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    path = tmp_path / f"{name}.jsonl"
    path.write_bytes(path.read_bytes()[:-30])
    dataset.export_artists(["a", "b"], out_dir=str(tmp_path))
    assert _state(tmp_path) == WHOLE


def test_chart_fetches_a_lost_row_again(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_chart", lambda path: _artist("a").discography)
    dataset.export_chart(out_dir=str(tmp_path))
    path = tmp_path / "releases.jsonl"
    path.write_bytes(path.read_bytes()[:-30])
    dataset.export_chart(out_dir=str(tmp_path))
    assert [r["rym_id"] for r in dataset.read_dataset(str(path))] == ["a/1", "a/2", "a/3"]


def test_a_done_file_cut_inside_a_letter_is_repaired(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    dataset.export_artists(["a", "björk"], out_dir=str(tmp_path))
    done = tmp_path / "artists.done"
    done.write_bytes(done.read_bytes()[:-4])  # inside the two bytes of "ö"
    dataset.export_artists(["a", "björk"], out_dir=str(tmp_path))
    assert done.read_text(encoding="utf-8").split() == ["a", "björk"]
    assert len(dataset.read_dataset(str(tmp_path / "artists.jsonl"))) == 2


def test_each_row_is_on_disk_before_its_done_mark(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "get_artist", _artist)
    synced = {}
    fsync = os.fsync

    def record(fd):
        name = os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))
        if name.endswith(".jsonl"):
            done = tmp_path / name.replace("jsonl", "done")
            rows = (tmp_path / name).read_text().count("\n")
            marks = done.read_text().count("\n") if done.exists() else 0
            synced.setdefault(name, []).append((rows, marks))
        fsync(fd)

    monkeypatch.setattr(os, "fsync", record)
    dataset.export_artists(["a"], out_dir=str(tmp_path))
    assert synced == {"releases.jsonl": [(1, 0), (2, 1), (3, 2)],
                      "artists.jsonl": [(1, 0)]}


@pytest.mark.parametrize("export", ["artists", "chart"])
def test_a_release_without_a_title_is_fetched_once_more_at_most(
        monkeypatch, tmp_path, capsys, export):
    calls = []

    def artist(slug):
        calls.append(slug)
        record = _artist(slug)
        record.discography[1].title = ""
        return record

    monkeypatch.setattr(dataset, "get_artist", artist)
    monkeypatch.setattr(dataset, "get_chart", lambda path: artist("a").discography)
    run = {"artists": lambda: dataset.export_artists(["a"], out_dir=str(tmp_path)),
           "chart": lambda: dataset.export_chart(out_dir=str(tmp_path))}[export]
    run()
    assert "a/2 has no title" in capsys.readouterr().err
    before = (tmp_path / "releases.jsonl").read_bytes()
    run()
    run()
    assert (tmp_path / "releases.jsonl").read_bytes() == before
    if export == "artists":
        assert calls == ["a"]
