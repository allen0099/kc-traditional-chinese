"""pull 記錄外部翻譯的自我檢查：uv run python tests/test_external.py"""
import os
import tempfile
from pathlib import Path

os.environ["KC_TC_ROOT"] = tempfile.mkdtemp()
from kc_tc import sync  # noqa: E402
from kc_tc.common import TRANS_DIR, save_baseline  # noqa: E402

d: Path = TRANS_DIR / "c"
d.mkdir(parents=True)
(d / "en.properties").write_text("same=S\nchg=C\nnew=N\nmine=M\nboth=B\n")
(d / "zh_Hant.properties").write_text("same=同\nchg=舊\nmine=本地\nboth=本地\n")
save_baseline("c", {"same": "同", "chg": "舊", "mine": "原", "both": "原"})

res = sync.merge_pull("c", "same=同\nchg=新\nnew=外部\nmine=原\nboth=遠端\n".encode())
assert res.updated == {"chg": ("舊", "新"), "new": ("", "外部")}, res   # 含全新的 key
assert res.kept == ["mine"] and res.conflicts == ["both"], res

sync.record_external("c", res.updated, {("new", "外部"): "neko"})
ext = sync.load_external()["c"]
assert ext["new"]["author"] == "neko" and ext["chg"]["author"] == ""
sync.mark_synced("c", {"chg": "再改"})                  # 改過並上傳 → 離開清單
assert list(sync.load_external()["c"]) == ["new"]
sync.ack_external("c", "new")
assert sync.load_external() == {}
print("ok")
