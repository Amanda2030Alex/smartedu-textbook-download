#!/usr/bin/env python3
"""国家中小学智慧教育平台（basic.smartedu.cn）教材 PDF 下载工具。

自包含：抓目录 -> 按条件筛选 -> 用本机登录凭据签名下载 PDF。
全程只依赖 Python 标准库，不需安装第三方包。

子命令：
  catalog  抓取/刷新全量教材目录（缓存到 ~/.cache/smartedu_books）
  list     按学段/学科/版本/年级筛选，列出书单（不下载）
  download 按同样条件下载 PDF，按 学段/学科/版本/书名.pdf 归档
  audio    下载某本书的关联音频（英语课文听力等）

凭据：默认读取 ~/Library/Application Support/tchMaterial-parser/data.json
     若不存在，用 --token 指定包含 access_token / mac_key / token_diff 的 JSON。
     凭据约 7 天过期，过期后需重新登录平台取 token（见 references/api_reference.md）。
"""
import argparse
import base64
import hashlib
import hmac
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote, unquote, urlsplit

CACHE = os.path.expanduser("~/.cache/smartedu_books")
TOKEN_PATH = os.path.expanduser(
    "~/Library/Application Support/tchMaterial-parser/data.json"
)
TAGS_URL = "https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/tags/tch_material_tag.json"
VERSION_URL = (
    "https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/version/data_version.json"
)
DETAIL_TPL = (
    "https://s-file-1.ykt.cbern.com.cn/zxx/ndrv2/resources/tch_material/details/{cid}.json"
)
AUDIO_TPL = "https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/{cid}/relation_audios.json"
CDN_PREFIX = "https://r1-ndr-private.ykt.cbern.com.cn"
DIMS = {
    "stage": "zxxxd",
    "subject": "zxxxk",
    "edition": "zxxbb",
    "grade": "zxxnj",
    "volume": "zxxcc",
}
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
)


def get_json(url, headers=None):
    req = urllib.request.Request(quote(url, safe=":/?=&%#"), headers=headers or {"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------- 目录 ----------
def ensure_catalog(refresh=False):
    os.makedirs(CACHE, exist_ok=True)
    parts_path = os.path.join(CACHE, "parts.json")
    if os.path.exists(parts_path) and not refresh:
        return json.load(open(parts_path, encoding="utf-8")), os.path.join(CACHE, "tags.json")
    print("抓取标签树与版本索引 ...", flush=True)
    tags = get_json(TAGS_URL)
    ver = get_json(VERSION_URL)
    json.dump(tags, open(os.path.join(CACHE, "tags.json"), "w", encoding="utf-8"), ensure_ascii=False)
    urls = [u.strip() for u in ver["urls"].split(",") if u.strip()]
    books = []
    for i, u in enumerate(urls, 1):
        chunk = get_json(u)
        books.extend(chunk)
        print(f"  分片 {i}/{len(urls)}：{len(chunk)} 本", flush=True)
    json.dump(books, open(parts_path, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"目录共 {len(books)} 本，已缓存到 {CACHE}", flush=True)
    return books, os.path.join(CACHE, "tags.json")


def dim(book, key):
    did = DIMS.get(key, key)
    return next(
        (t.get("tag_name") for t in book.get("tag_list", []) if t.get("tag_dimension_id") == did),
        None,
    )


def filter_books(books, args):
    out = []
    for b in books:
        ok = True
        for key in ("stage", "subject", "edition", "grade"):
            val = getattr(args, key, None)
            if val and dim(b, key) not in val:
                ok = False
                break
        if ok:
            out.append(b)
    seen = set()
    uniq = []
    for b in out:
        if b["id"] in seen:
            continue
        seen.add(b["id"])
        uniq.append(b)
    return uniq


def print_dim_stats(books, key):
    from collections import Counter

    c = Counter(dim(b, key) for b in books)
    for name, n in c.most_common():
        print(f"  {name or '(未标注)'}: {n}")


# ---------- 凭据与签名 ----------
def load_cred(path=None):
    p = os.path.expanduser(path or TOKEN_PATH)
    if not os.path.exists(p):
        raise SystemExit(f"未找到登录凭据 {p}\n请先按 references/api_reference.md 获取 token，或用 --token 指定。")
    d = json.load(open(p, encoding="utf-8"))
    for k in ("access_token", "mac_key", "token_diff"):
        if k not in d:
            raise SystemExit(f"凭据文件缺少字段 {k}")
    return d


class Signer:
    """复刻平台 MAC 签名：X-ND-AUTH = MAC id/nonce/mac。"""

    ALPHA = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    def __init__(self, cred):
        self.token = cred["access_token"]
        self.mac_key = cred["mac_key"]
        self.diff = int(cred["token_diff"])

    def _nonce(self):
        suf = "".join(self.ALPHA[math.ceil(35 * random.random())] for _ in range(8))
        return f"{int(time.time() * 1000) + self.diff}:{suf}"

    def header(self, url, method="GET"):
        p = urlsplit(url)
        rel = unquote(p.path) + ("?" + p.query if p.query else "")
        nonce = self._nonce()
        text = f"{nonce}\n{method.upper()}\n{rel}\n{p.hostname or ''}\n"
        mac = base64.b64encode(
            hmac.new(self.mac_key.encode(), text.encode(), hashlib.sha256).digest()
        ).decode()
        return f'MAC id="{self.token}",nonce="{nonce}",mac="{mac}"'

    def fetch(self, url, retry=6):
        last = None
        for i in range(retry):
            try:
                req = urllib.request.Request(
                    quote(url, safe=":/?=&%#"),
                    headers={
                        "Authorization": "Bearer 0",
                        "Origin": "https://basic.smartedu.cn",
                        "Referer": "https://basic.smartedu.cn/",
                        "User-Agent": UA,
                        "X-ND-AUTH": self.header(url),
                    },
                )
                with urllib.request.urlopen(req, timeout=90) as r:
                    return r.read()
            except Exception as e:  # noqa: BLE001
                last = e
                if i < retry - 1:
                    time.sleep(1 + i * 2)
        raise last


# ---------- 资源解析 ----------
def pdf_url(cid, signer):
    data = json.loads(signer.fetch(DETAIL_TPL.format(cid=cid)).decode("utf-8"))
    for it in data.get("ti_items", []):
        if it.get("ti_file_flag") == "source" and (it.get("ti_format") or "pdf") == "pdf":
            return it["ti_storage"].replace("cs_path:${ref-path}", CDN_PREFIX)
    raise RuntimeError(f"教材 {cid} 元数据里没有 PDF 源")


def clean(s):
    return "".join(c for c in s if c not in "/").replace(":", "：")


def maybe_download(signer, url, path, test=None):
    if os.path.exists(path) and os.path.getsize(path) > 10_000:
        if test is None or open(path, "rb").read(len(test)) == test:
            return "skip"
    data = signer.fetch(url)
    if test and data[: len(test)] != test:
        raise ValueError(f"下载内容格式不符：{data[:16]!r}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return f"{len(data) / 1024 / 1024:.1f}MB"


def cmd_download(args, books, signer):
    out = os.path.expanduser(args.out)
    ok, fail = 0, []
    for i, b in enumerate(books, 1):
        folder = os.path.join(out, *(dim(b, k) or "未分类" for k in ("stage", "subject", "edition")))
        path = os.path.join(folder, clean(b["title"]) + ".pdf")
        try:
            url = pdf_url(b["id"], signer)
            res = maybe_download(signer, url, path, test=b"%PDF-")
            ok += 1
            print(f"[{i}/{len(books)}] {res} {b['title'][:44]}", flush=True)
        except Exception as e:  # noqa: BLE001
            fail.append((b["title"], str(e)))
            print(f"[{i}/{len(books)}] FAIL {b['title'][:40]} :: {e}", flush=True)
    print(f"完成 {ok} / {len(books)}，失败 {len(fail)}", flush=True)
    for t, e in fail[:20]:
        print("  FAIL", t[:50], e[:90], flush=True)


def cmd_audio(args, books, signer):
    out = os.path.expanduser(args.out)
    ok, fail = 0, []
    for b in books:
        try:
            audios = json.loads(signer.fetch(AUDIO_TPL.format(cid=b["id"])).decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            fail.append((b["title"], str(e)))
            continue
        folder = os.path.join(out, *(dim(b, k) or "未分类" for k in ("stage", "subject", "edition")))
        for a in audios:
            src = next((i for i in a.get("ti_items", []) if i.get("ti_file_flag") == "source"), {})
            if src.get("ti_format") not in ("mp3", "wav", "m4a"):
                continue
            url = (src.get("ti_storage") or "").replace("cs_path:${ref-path}", CDN_PREFIX)
            g = a.get("global_title")
            title = (g.get("zh-CN") if isinstance(g, dict) else g) or a.get("title") or a.get("id")
            path = os.path.join(folder, clean(b["title"] + " — " + str(title) + ".mp3"))
            try:
                res = maybe_download(signer, url, path)
                ok += 1
                if res != "skip":
                    print(f"  {res} {str(title)[:40]}", flush=True)
            except Exception as e:  # noqa: BLE001
                fail.append((str(title), str(e)))
    print(f"音频完成 {ok}，失败 {len(fail)}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="国家中小学智慧教育平台教材下载")
    ap.add_argument("cmd", choices=["catalog", "list", "download", "audio"])
    ap.add_argument("--stage", nargs="+", help="学段，如 小学 初中 高中")
    ap.add_argument("--subject", nargs="+", help="学科，如 语文 数学 地理 生物学")
    ap.add_argument("--edition", nargs="+", help="版本，如 人教版 统编版 北师大版")
    ap.add_argument("--grade", nargs="+", help="年级，如 七年级 八年级")
    ap.add_argument("--out", default="~/Desktop/教材", help="输出根目录")
    ap.add_argument("--token", help="凭据 JSON 路径（默认本机 tchMaterial-parser/data.json）")
    ap.add_argument("--refresh", action="store_true", help="强制刷新目录缓存")
    ap.add_argument("--show-dims", help="列出某维度取值：stage/subject/edition/grade")
    args = ap.parse_args()

    books, _ = ensure_catalog(args.refresh)
    if args.cmd == "catalog":
        print(f"目录已就绪：{len(books)} 本，缓存于 {CACHE}")
        return
    if args.show_dims:
        print_dim_stats(books, args.show_dims)
        return
    sel = filter_books(books, args)
    print(f"筛选结果 {len(sel)} 本", flush=True)
    if args.cmd == "list":
        for b in sel:
            print(
                "  ",
                " / ".join(str(dim(b, k) or "") for k in ("stage", "subject", "edition", "grade", "volume")),
                "|",
                b["title"],
            )
        return
    signer = Signer(load_cred(args.token))
    if args.cmd == "download":
        cmd_download(args, sel, signer)
    elif args.cmd == "audio":
        cmd_audio(args, sel, signer)


if __name__ == "__main__":
    main()
