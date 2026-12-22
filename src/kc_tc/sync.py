"""本地譯文與 Weblate 的三方比對（基準、本地、Weblate 現值）。"""
from __future__ import annotations

import json
import threading
import urllib.error
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date

from .common import (BASELINE_DIR, LANG, PROJECT, ROOT, TRANS_DIR, Conflict, api_list, api_request, components, load_baseline,
                     insert_value, load_needs_edit, load_values, parse_properties, save_baseline, save_needs_edit,
                     unescape, write_values, zh_path)

# Weblate 檢閱狀態（名稱與 Weblate 繁中介面一致）
STATES = {"needs-editing": 10, "translated": 20, "approved": 30}
STATE_LABELS = {"needs-editing": "需要編輯", "translated": "等候檢閱", "approved": "已核可"}
# unit 的 state 數值 → 顯示名稱（0 未翻譯、100 唯讀不在上傳選項內）
REMOTE_STATE_LABELS = {0: "未翻譯", 10: "需要編輯", 11: "需要重寫", 12: "需要檢查", 20: "等候檢閱", 30: "已核可",
                       100: "唯讀"}


@dataclass
class Change:
    component: str
    key: str
    en: str
    base: str          # 上次同步時的值
    local: str         # 本地現值
    remote: str | None = None   # Weblate 現值（未查詢時為 None）
    unit_url: str = ""
    web_url: str = ""
    status: str = "local"       # local（未比對）/ push / conflict / synced / missing
    remote_state: int | None = None   # Weblate 上的檢閱狀態（見 REMOTE_STATE_LABELS）
    has_suggestion: bool = False
    has_comment: bool = False

    @property
    def id(self) -> str:
        return f"{self.component}\x1f{self.key}"


def local_changes(only: list[str] | None = None) -> list[Change]:
    """本地譯文與基準不同的字串（不需要連線）。"""
    out = []
    for comp in components():
        if only and comp not in only:
            continue
        base = load_baseline(comp)
        if base is None:
            continue
        en = {k: unescape(e.value) for k, e in parse_properties(TRANS_DIR / comp / "en.properties").items()}
        for key, val in load_values(zh_path(comp)).items():
            if val != base.get(key, ""):
                out.append(Change(comp, key, en.get(key, ""), base.get(key, ""), val))
    return out


def fetch_units(component: str, token: str | None) -> dict[str, dict]:
    """{key: unit}，unit 端點 page_size 最大 10000，通常 1 次請求即可。"""
    units = api_list(f"translations/{PROJECT}/{component}/{LANG}/units/?page_size=10000", token)
    # context 保留 .properties 的跳脫（如 flow.reset\ credentials），與 parse_properties 一樣去掉反斜線
    return {u["context"].replace("\\", ""): u for u in units}


def needs_edit_of(units: dict[str, dict]) -> dict[str, dict]:
    """從 unit 列表取出需要編輯的字串（state 10–19：需要編輯／需要重寫／需要檢查，通常是英文原文改過）。"""
    return {k: {"state": u["state"], "previous_source": u.get("previous_source") or ""}
            for k, u in units.items() if 10 <= (u.get("state") or 0) < 20}


def compare(changes: list[Change], token: str | None) -> list[Change]:
    """查詢 Weblate 現值並判斷每條的狀態。"""
    for comp in sorted({c.component for c in changes}):
        units = fetch_units(comp, token)
        for c in changes:
            if c.component != comp:
                continue
            u = units.get(c.key)
            if u is None:
                c.status, c.remote = "missing", None
                continue
            c.remote = (u["target"] or [""])[0]
            c.unit_url, c.web_url = u["url"], u["web_url"]
            c.remote_state = u.get("state")
            c.has_suggestion, c.has_comment = bool(u.get("has_suggestion")), bool(u.get("has_comment"))
            if c.remote == c.local:
                c.status = "synced"
            elif c.remote == c.base:
                c.status = "push"
            else:
                c.status = "conflict"
    return changes


_BASELINE_LOCK = threading.Lock()   # upload_many 平行上傳時，避免同時讀寫 baseline/
UPLOAD_WORKERS = 4                   # 每個請求往返約 1 秒以上，平行送出才不會一條條慢慢等


def upload(c: Change, token: str, state: int) -> None:
    """更新單一字串並同步基準。c.status 必須是 push（或使用者決定覆蓋的 conflict）。"""
    api_request(c.unit_url, token, method="PATCH", data={"target": [c.local], "state": state})
    with _BASELINE_LOCK:
        mark_synced(c.component, {c.key: c.local})
        needs = load_needs_edit()
        if c.key in needs.get(c.component, {}):
            if state >= 20:
                del needs[c.component][c.key]
            else:
                needs[c.component][c.key]["state"] = state
            save_needs_edit(needs)


def upload_many(changes: list[Change], token: str, state: int,
                on_done: Callable[[Change, Exception | None], None]) -> None:
    """平行上傳多條字串；每條完成（或失敗）時呼叫 on_done(change, 例外或 None)。"""
    def one(c: Change) -> None:
        try:
            upload(c, token, state)
        except Exception as e:  # noqa: BLE001 — 交給呼叫端顯示
            on_done(c, e)
        else:
            on_done(c, None)

    with ThreadPoolExecutor(UPLOAD_WORKERS) as pool:
        list(pool.map(one, changes))


def mark_synced(component: str, values: dict[str, str]) -> None:
    base = load_baseline(component) or {}
    base.update(values)
    save_baseline(component, base)


# ---------------------------------------------------------------- 檢閱（等候檢閱 → 已核可）

REVIEW_FILE = ROOT / ".cache" / "review.json"   # 本地檢閱狀態，不進 git


@dataclass
class ReviewItem:
    component: str
    key: str
    en: str
    remote: str                  # 載入時 Weblate 上的譯文
    unit_url: str
    web_url: str
    reviewed: str | None = None  # 本地標記已檢閱時的譯文，批次核可時上傳這個值
    local: str | None = None     # 本地譯文（不存檔，顯示前由 refresh_local 更新）

    @property
    def id(self) -> str:
        return f"{self.component}\x1f{self.key}"


def load_review() -> list[ReviewItem] | None:
    """讀取本地檢閱清單；還沒從 Weblate 載入過時回傳 None。"""
    if not REVIEW_FILE.exists():
        return None
    return [ReviewItem(**d) for d in json.loads(REVIEW_FILE.read_text(encoding="utf-8"))["items"]]


def save_review(items: list[ReviewItem]) -> None:
    REVIEW_FILE.parent.mkdir(exist_ok=True)
    data = [{k: v for k, v in vars(r).items() if k != "local"} for r in items]
    REVIEW_FILE.write_text(json.dumps({"items": data}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def refresh_local(items: list[ReviewItem]) -> None:
    local = {comp: load_values(zh_path(comp)) for comp in {r.component for r in items}}
    for r in items:
        r.local = local[r.component].get(r.key)


def fetch_review(token: str | None, old: list[ReviewItem] | None = None) -> list[ReviewItem]:
    """Weblate 上等候檢閱（state 20）的字串，每個組件 1 次請求。
    Weblate 譯文沒變的字串保留原本的已檢閱標記。"""
    marks = {r.id: r for r in old or []}
    out = []
    for comp in components():
        units = api_list(f"translations/{PROJECT}/{comp}/{LANG}/units/?q=state:translated&page_size=1000", token)
        for u in units:
            r = ReviewItem(comp, u["context"].replace("\\", ""), (u["source"] or [""])[0], (u["target"] or [""])[0],
                           u["url"], u["web_url"])
            if (m := marks.get(r.id)) and m.remote == r.remote:
                r.reviewed = m.reviewed
            out.append(r)
    out.sort(key=lambda r: (r.component, r.key))
    return out


def approve(r: ReviewItem, value: str, token: str) -> None:
    """確認 Weblate 現值是載入時的譯文（或已是 value）後，以 value 為譯文設為已核可，並同步基準。"""
    u = json.loads(api_request(r.unit_url, token))
    if (u["target"] or [""])[0] not in (r.remote, value):
        raise Conflict("Weblate 上的譯文在載入後被修改，請重新載入")
    # Weblate 要求 state 與 target 一起送
    api_request(r.unit_url, token, method="PATCH", data={"target": [value], "state": STATES["approved"]})
    with _BASELINE_LOCK:
        mark_synced(r.component, {r.key: value})
        needs = load_needs_edit()
        if needs.get(r.component, {}).pop(r.key, None) is not None:
            save_needs_edit(needs)
    r.remote = value


# ---------------------------------------------------------------- 外部翻譯（不是從本地上傳、由 pull 帶進來的譯文）

EXTERNAL = BASELINE_DIR / "external.json"
_EXTERNAL_LOCK = threading.Lock()


def load_external() -> dict[str, dict[str, dict]]:
    """尚未看過的外部譯文：{組件: {key: {"old", "new", "author", "pulled"}}}。
    基準已不是當時的譯文（之後又上傳或更新過、或 key 已移除）的略過。"""
    data = json.loads(EXTERNAL.read_text(encoding="utf-8")) if EXTERNAL.exists() else {}
    out = {}
    for comp, items in data.items():
        base = load_baseline(comp) or {}
        if kept := {k: v for k, v in items.items() if base.get(k) == v["new"]}:
            out[comp] = kept
    return out


def save_external(data: dict[str, dict[str, dict]]) -> None:
    data = {c: dict(sorted(v.items())) for c, v in sorted(data.items()) if v}
    EXTERNAL.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def record_external(component: str, updated: dict[str, tuple[str, str]], authors: dict[tuple[str, str], str]) -> None:
    with _EXTERNAL_LOCK:
        data = load_external()
        data.setdefault(component, {}).update({
            k: {"old": old, "new": new, "author": authors.get((k, new), ""), "pulled": date.today().isoformat()}
            for k, (old, new) in updated.items()})
        save_external(data)


def ack_external(component: str = "", key: str = "") -> None:
    """標為已看過；不指定 key 時全部清除。"""
    with _EXTERNAL_LOCK:
        data = load_external() if key else {}
        data.get(component, {}).pop(key, None)
        save_external(data)


def fetch_authors(component: str, units: dict[str, dict], token: str | None) -> dict[tuple[str, str], str]:
    """{(key, 譯文): Weblate 使用者名稱}。查不到就沒有：Weblate 重建組件後不保留逐條紀錄。"""
    # ponytail: 只看最近 1000 筆變更，兩次 pull 之間超過這個量時較舊的會顯示作者不明
    try:
        data = json.loads(api_request(f"translations/{PROJECT}/{component}/{LANG}/changes/?page_size=1000", token))
    except urllib.error.HTTPError:
        return {}   # 作者只供參考，查詢失敗不影響 pull
    keys = {u["url"]: k for k, u in units.items()}
    out: dict[tuple[str, str], str] = {}
    for c in data["results"]:   # 新的在前；2、5 是使用者修改、新增譯文
        if c["action"] in (2, 5) and c["user"] and c["unit"] in keys:
            out.setdefault((keys[c["unit"]], c["target"]), c["user"].rstrip("/").rsplit("/", 1)[-1])
    return out


# ---------------------------------------------------------------- pull 合併

@dataclass
class MergeResult:
    kept: list[str]        # 保留本地修改（Weblate 沒動；含 Weblate 上仍未翻譯的新翻譯）
    conflicts: list[str]   # 雙方都改：保留本地值，基準維持舊值，上傳時會標為衝突
    dropped: list[str]     # Weblate 已沒有這個 key，本地修改捨棄
    updated: dict[str, tuple[str, str]]   # Weblate 端新增或更新、直接套用的譯文：{key: (舊值, 新值)}


def merge_pull(component: str, remote_bytes: bytes) -> MergeResult:
    """把 Weblate 下載的檔案與本地未上傳的修改合併後寫入。"""
    path = zh_path(component)
    base = load_baseline(component)
    local = load_values(path)
    path.write_bytes(remote_bytes)
    remote = load_values(path)
    res = MergeResult([], [], [], {})

    if base is None:   # 第一次：直接以 Weblate 為準
        save_baseline(component, remote)
        return res

    reapply: dict[str, tuple[str, str]] = {}
    added: dict[str, str] = {}
    source = parse_properties(TRANS_DIR / component / "en.properties")
    new_base = dict(remote)
    for key, lv in local.items():
        bv = base.get(key, "")
        rv = remote.get(key)
        if lv == bv:
            continue                          # 本地沒改
        if rv is None:
            # Weblate 匯出的檔案不含未翻譯的 key：原文還在就是本地新翻譯，原文也沒了才捨棄
            if key in source:
                added[key] = lv
                res.kept.append(key)
            else:
                res.dropped.append(key)
        elif rv == lv:
            continue                          # 已同步
        elif rv == bv:
            reapply[key] = (rv, lv)
            res.kept.append(key)
        else:
            reapply[key] = (rv, lv)
            new_base[key] = bv                # 維持舊基準，讓上傳時判為衝突
            res.conflicts.append(key)
    res.updated = {k: (base.get(k, ""), rv) for k, rv in remote.items()
                   if rv != base.get(k, "") and local.get(k, "") == base.get(k, "")}
    if reapply:
        write_values(component, reapply, path)
    for key, lv in added.items():
        insert_value(component, key, lv, path)
    save_baseline(component, new_base)
    return res
