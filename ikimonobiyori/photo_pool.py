"""ページに載せる写真を、同じ写真は 1 回だけ埋め込む小さな入れ物(段階39 A-6)。

同じ種のカードが 1 ページに何度も出ても、画像のデータ(base64)は CSS に 1 回だけ書き、カードはクラスで参照する。
CSP は `default-src 'none'; img-src data:; style-src 'unsafe-inline'` のまま(JavaScript なし。CSS の background-image の data: は img-src に含まれる)。
縮小・再圧縮はしない(外部ライブラリを足さない)。画像のバイト列が同じものを同じ番号にする。

2026-12-11: 枠は横 4:縦 3 のまま。横長の写真(幅 / 高さ が LANDSCAPE_MIN 以上)だけ今までどおり枠いっぱいに切り取り、
縦長・正方形・やや横長の写真は、切らずに写真の全体を見せる(上下か左右に地の色の帯。縦長の鳥の頭が切れていた)。
大きさは画像のヘッダーから読む(image_size)。読めない画像は今までどおり。カードの HTML(クラス)は変えない。

2026-12-12(指示書 page-layout-20261212 §3-8): 「全体を見せる」(background-size: contain)は、枠の左右に灰色の帯が出た
(写真の加工ではなく、この CSS が原因)。縦長・正方形・やや横長の写真も 4:3 の枠に切り抜く(帯を付けない)。
生きものの頭が切れないように、切り抜く位置は上寄り(PORTRAIT_CSS)。横長の写真は今までどおり中央。

2026-12-12 続き(指示書 page-layout-followup §2。本人の決定): 上寄りの切り抜きでも縦長の鳥の頭や足が切れた(オオタカ)。
縦長・正方形・やや横長の写真(幅 / 高さ が LANDSCAPE_MIN 未満)は切らずに全体を見せ(contain)、空いたところには
同じ写真を拡大してぼかし、少し暗くしたものを敷く(灰色の帯を出さない)。画像のデータは 1 回だけ埋め込み、
疑似要素 2 つ(::before = ぼかした背景、::after = 写真の全体)が background-image を inherit で受ける。
横長の写真は今までどおり枠いっぱいに切り抜く。カードの HTML(クラス)は変えない。"""
import base64
import hashlib
import html

from . import image_size

MIME = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
LANDSCAPE_MIN = 1.25      # この比より横長の写真は、枠(4:3 = 1.33)の中央で切り取る(上下を 6% まで切る)
# 縦長・正方形など(LANDSCAPE_MIN 未満): 写真の全体(contain)と、同じ写真のぼかした背景。{sel} は「.ph3」などの並び。
# 背景は枠より少し大きく敷いて(inset)ぼかしの縁が透けないようにし、写真と見分けやすいように少し暗くする(brightness)。
PORTRAIT_CSS = ("{sel} {{ position: relative; overflow: hidden; }}\n"
                "{before} {{ content: \"\"; position: absolute; inset: -12%; background-image: inherit; background-size: cover; "
                "background-position: center; filter: blur(14px) brightness(0.72) saturate(0.9); }}\n"
                "{after} {{ content: \"\"; position: absolute; inset: 0; background-image: inherit; background-size: contain; "
                "background-position: center; background-repeat: no-repeat; }}")
BASE_CSS = ".ph { display: block; width: 100%; aspect-ratio: 4 / 3; background-size: cover; background-position: center; background-repeat: no-repeat; background-color: #e7ebe8; border-radius: 0.3rem; }"


class PhotoPool:
    def __init__(self, max_bytes=None):
        self.max_bytes = max_bytes          # 埋め込む画像（base64 後）の合計の上限。超える新しい画像は載せない（None なら無制限）
        self.skipped = 0                    # 上限で載せなかった画像の数
        self.encoded = 0
        self._ids = {}          # sha256 → 番号
        self._css = []          # 番号順の CSS 規則
        self._fit = []          # 切らずに全体を見せる写真の番号(縦長・正方形など)
        self.refs = 0           # 参照した回数
        self.bytes = 0          # 埋め込んだ画像のバイト数(重複を除く)

    def tag(self, meta, data, alt):
        """→ <div class="ph phN" role="img" aria-label="alt"></div>。同じ画像は同じ番号。上限を超える新しい画像は None（呼び出し側は名前だけの行に回す）。"""
        key = hashlib.sha256(data).hexdigest()
        n = self._ids.get(key)
        if n is None:
            size = (len(data) + 2) // 3 * 4
            if self.max_bytes is not None and self.encoded + size > self.max_bytes:
                self.skipped += 1
                return None
            self.encoded += size
            n = len(self._ids) + 1
            self._ids[key] = n
            uri = f"data:{MIME[meta['image_type']]};base64," + base64.b64encode(data).decode("ascii")
            if image_size.is_landscape(image_size.size(data), LANDSCAPE_MIN) is False:
                self._fit.append(n)
            self._css.append(f'.ph{n} {{ background-image: url("{uri}"); }}')
            self.bytes += len(data)
        self.refs += 1
        return f'<div class="ph ph{n}" role="img" aria-label="{html.escape(str(alt), quote=True)}"></div>'

    def fits(self, data):
        """この画像を（まだ載せていなければ）載せられるか。載せ済みの画像・上限なしは真。"""
        if self.max_bytes is None or hashlib.sha256(data).hexdigest() in self._ids:
            return True
        return self.encoded + (len(data) + 2) // 3 * 4 <= self.max_bytes

    def css(self):
        out = [BASE_CSS] + self._css
        if self._fit:                                   # 全体を見せる写真の規則は 1 回だけ(番号を並べる)
            out.append(PORTRAIT_CSS.format(sel=", ".join(f".ph{n}" for n in self._fit),
                                           before=", ".join(f".ph{n}::before" for n in self._fit),
                                           after=", ".join(f".ph{n}::after" for n in self._fit)))
        return "\n".join(out)

    @property
    def fitted(self):
        """切らずに全体を見せる(ぼかした背景を敷く)写真の数。"""
        return len(self._fit)

    @property
    def unique(self):
        return len(self._ids)
