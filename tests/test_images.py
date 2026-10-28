"""Pictures in notes: local files vs links, downloads (the sign-in only goes to Notion), and uploads on save."""
import pytest

from notion_feed_reader import images
from notion_feed_reader.models import Block, Entry
from notion_feed_reader.notes import NoteDraft
from notion_feed_reader.tk_ui.icons import png

PNG = png("#ff0000", bytes([255] * 16), 4)  # a 4 x 4 red picture
SPACE = "22222222-2222-2222-2222-222222222222"
PAGE = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"


def test_local_files_and_links_are_told_apart(tmp_path):
    pic = tmp_path / "Screen shot.png"
    pic.write_bytes(PNG)
    uri = pic.as_uri()
    assert images.is_local(str(pic)) and images.is_local(uri)
    assert images.local_path(uri) == pic
    assert not images.is_local("https://example.com/a.png") and not images.is_local("attachment:abc:a.png")
    assert images.read_local(uri) == ("Screen shot.png", PNG)
    assert images.content_type("x.bin", PNG) == "image/png" and images.content_type("a.JPG") == "image/jpeg"
    assert images.is_notion_host("https://www.notion.so/image/x") and not images.is_notion_host("https://evil.example/notion.so")


def test_cache_keeps_the_newest_pictures_within_its_limit():
    cache = images.ImageCache(limit=10)
    cache.put("a", b"12345")
    cache.put("b", b"12345")
    cache.get("a")              # a is now the newest
    cache.put("c", b"12345")    # over the limit: the oldest (b) goes
    assert cache.get("a") and cache.get("c") and cache.get("b") is None
    cache.mark_failed("x")
    assert cache.failed("x")


def test_the_sign_in_is_only_sent_to_notion(monkeypatch):
    from notion_feed_reader.notion.internal import InternalNotionClient
    c = InternalNotionClient("secret-token", "u1", host="https://app.notion.com")
    calls = []
    monkeypatch.setattr(images, "download", lambda url, session=None, timeout=20.0: calls.append((url, session)) or PNG)
    proxy = "https://www.notion.so/image/attachment%3Aabc%3Aa.png?table=block&id=b1&cache=v2"
    assert c.fetch_image(proxy) == PNG
    assert calls[-1] == ("https://app.notion.com/image/attachment%3Aabc%3Aa.png?table=block&id=b1&cache=v2",
                         c.session)  # Notion's image address, on the host in use, with the sign-in
    c.fetch_image("https://example.com/a.png")
    assert calls[-1] == ("https://example.com/a.png", None)  # anything else: no session, no cookie
    c.fetch_image("https://www.notion.so/some/other/path.png")
    assert calls[-1][1] is None


def _internal_writer(monkeypatch, tmp_path):
    from notion_feed_reader.notion.internal import InternalNotionClient
    c = InternalNotionClient("tok", "u1")
    sent, puts = [], []

    def post(endpoint, payload, retries=4, headers=None):
        sent.append((endpoint, payload))
        if endpoint == "getUploadFileUrl":
            return {"url": f"https://prod-files-secure.s3.us-west-2.amazonaws.com/{SPACE}/"
                           "99999999-9999-9999-9999-999999999999/Screen_shot.png",
                    "signedPutUrl": "https://s3.example/put?sig=1"}
        return {}
    c._post = post

    class Resp:
        status_code = 200
    monkeypatch.setattr(__import__("requests"), "put",
                        lambda url, data=None, headers=None, timeout=None: puts.append((url, data, headers)) or Resp())
    page = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
    c.store.merge({"block": {
        page: {"spaceId": SPACE, "value": {"value": {"id": page, "type": "page", "space_id": SPACE, "content": []},
                                           "role": "editor"}},
        "old-img": {"spaceId": SPACE, "value": {"value": {"id": "old-img", "type": "image", "space_id": SPACE,
                                                          "file_ids": ["f-old"]}, "role": "editor"}}}})
    pic = tmp_path / "Screen shot.png"
    pic.write_bytes(PNG)
    return c, sent, puts, page, pic


def test_web_api_uploads_new_pictures_and_keeps_stored_ones(monkeypatch, tmp_path):
    from notion_feed_reader.models import Feed
    c, sent, puts, page, pic = _internal_writer(monkeypatch, tmp_path)
    feed = Feed(id="ffffffff-ffff-ffff-ffff-ffffffffffff", title="Notes", kind="page")
    entry = Entry(id=page, title="Note", blocks=[])
    stored = "https://www.notion.so/image/attachment%3Af-old%3Aold.png?table=block&id=old-img&cache=v2"
    draft = NoteDraft("Note", {}, "", prepared_blocks=[Block(type="image", url=pic.as_uri()),
                                                         Block(type="image", url=stored),
                                                         Block(type="image", url="https://example.com/a.png")])
    c.update_note(feed, entry, draft)
    upload = next(p for e, p in sent if e == "getUploadFileUrl")
    assert upload["name"] == "Screen shot.png" and upload["contentType"] == "image/png"
    assert upload["record"]["table"] == "block" and upload["record"]["spaceId"] == SPACE
    assert puts == [("https://s3.example/put?sig=1", PNG, {"Content-Type": "image/png"})]  # no cookie: plain PUT
    ops = next(p for e, p in sent if e == "saveTransactionsFanout")["transactions"][0]["operations"]
    imgs = [op["args"] for op in ops if op["command"] == "set" and isinstance(op["args"], dict)
            and op["args"].get("type") == "image"]
    assert imgs[0]["format"]["display_source"].endswith("/Screen_shot.png")
    assert imgs[0]["file_ids"] == ["99999999-9999-9999-9999-999999999999"]
    assert imgs[0]["id"] == upload["record"]["id"]  # uploaded for the block that shows it
    assert imgs[1]["format"]["display_source"] == "attachment:f-old:old.png" and imgs[1]["file_ids"] == ["f-old"]
    assert imgs[2]["format"]["display_source"] == "https://example.com/a.png" and "file_ids" not in imgs[2]
    sources = [op["args"]["primitiveOp"]["args"] for op in ops if op["command"] == "updateBlockPropertyValue"
               and op["path"] == ["properties", "source"]]
    assert sources[1] == [["attachment:f-old:old.png"]]


def test_official_api_uploads_pictures_with_the_file_upload_api(tmp_path):
    from notion_feed_reader.models import Feed
    from notion_feed_reader.notion.official import OfficialNotionClient
    c = OfficialNotionClient("secret_x")
    calls, sends = [], []

    def request(method, path, *, json=None, params=None, retries=4):
        calls.append((method, path, json))
        if path == "file_uploads":
            return {"id": f"up{len(calls)}", "upload_url": f"https://api.notion.com/v1/file_uploads/up{len(calls)}/send"}
        if path.startswith("pages/") and method == "GET":
            return {"id": PAGE, "properties": {"Name": {"type": "title"}}}
        return {"id": PAGE, "results": [], "has_more": False}
    c._request = request

    class Resp:
        status_code = 200
        text = ""

    def post(url, files=None, timeout=None, headers=None):
        sends.append((url, files["file"][0], files["file"][2], headers))
        return Resp()
    c.session.post = post
    c.fetch_image = lambda url: PNG  # a picture already stored in Notion (its link expires): uploaded again
    pic = tmp_path / "chart.png"
    pic.write_bytes(PNG)
    draft = NoteDraft("Note", {}, "", prepared_blocks=[
        Block(type="image", url=str(pic)),
        Block(type="image", url="https://prod-files-secure.s3.us-west-2.amazonaws.com/s/f/old.png?X-Amz=1"),
        Block(type="image", url="https://example.com/a.png")])
    c.update_note(Feed(id=PAGE, title="Notes", kind="page"), Entry(id=PAGE, title="Note", blocks=[]), draft)
    assert [s[1] for s in sends] == ["chart.png", "old.png"] and sends[0][2] == "image/png"
    assert sends[0][3] == {"Content-Type": None}  # multipart: requests sets the type
    children = next(j for m, p, j in calls if m == "PATCH" and p.endswith("/children"))["children"]
    first_upload = next(i for i, (m, p, j) in enumerate(calls) if p == "file_uploads") + 1
    assert children[0]["image"] == {"type": "file_upload", "file_upload": {"id": f"up{first_upload}"}, "caption": []}
    assert children[1]["image"]["type"] == "file_upload"
    assert children[2]["image"]["external"] == {"url": "https://example.com/a.png"}
    assert draft.prepared_blocks[0].url == str(pic)  # the editor's blocks are left as they were


def test_tk_preview_and_editor_show_pictures(tmp_path):
    from tests.conftest import new_tk_root
    from notion_feed_reader.tk_ui.preview import PreviewRenderer
    from notion_feed_reader.tk_ui.rich_editor import TkRichEditor
    from notion_feed_reader.tk_ui.tk_images import TkImageLoader
    import tkinter as tk
    root = new_tk_root()
    try:
        class Runner:  # runs at once, on this thread
            def run(self, fn, *args, on_done=None, on_failed=None, lock=None):
                try:
                    result = fn(*args)
                except Exception as exc:
                    on_failed(exc)
                else:
                    on_done(result)

        class Source:
            def fetch_image(self, url):
                return PNG
        loader = TkImageLoader(Runner(), lambda: Source())
        text = tk.Text(root)
        renderer = PreviewRenderer(text)
        renderer.image_loader = loader
        redrawn = []
        renderer.on_image_ready = lambda: redrawn.append(1)
        entry = Entry(id="e", title="Note", blocks=[Block(type="image", url="https://example.com/a.png")])
        renderer.render(entry)
        assert redrawn and loader.get("https://example.com/a.png") == PNG   # downloaded, then a redraw
        renderer.render(entry)
        assert text.dump("1.0", "end", image=True)                          # now shown as a picture

        pic = tmp_path / "local.png"
        pic.write_bytes(PNG)
        ed = TkRichEditor(root)
        ed.image_loader = loader
        ed.pack()
        ed.apply("image", url=str(pic))
        assert ed.text.dump("1.0", "end", image=True)                        # a thumbnail in the editor
        assert [b.url for b in ed.blocks() if b.type == "image"] == [str(pic)]  # the file, to upload on save
    finally:
        root.destroy()
