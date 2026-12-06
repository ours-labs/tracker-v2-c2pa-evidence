"""Tracker V2 のハードウェア不要・ローカル限定デモサーバー。

このファイルは、公開リポジトリをダウンロードした人が Raspberry Pi、カメラ、
Cloudflare、C2PA SDK を用意しなくても画面遷移とデータ構造を試せるようにする。
生成する映像・追跡状態・証拠はすべて合成データであり、実際の C2PA 署名や
実機追跡の結果ではない。デモを本番証拠として利用してはならない。
"""

# `argparse` は起動時のポート指定を受け取るために使う。
import argparse
# `hashlib` は生成したデモ画像について実際の SHA-256 を表示するために使う。
import hashlib
# `io` は Pillow が作った JPEG をメモリ上で受け渡すために使う。
import io
# `json` はブラウザへ渡す JSON を見やすい形で埋め込むために使う。
import json
# `threading` はストリーム生成と API 要求が同時に状態を更新しても安全にする。
import threading
# `time` は合成映像のアニメーションと MJPEG の更新間隔に使う。
import time
# `uuid` はデモ証拠レコードごとの識別子を生成するために使う。
import uuid
# `datetime` は UTC の記録時刻を作るために使う。
from datetime import datetime, timezone

# Flask は小さなローカル Web アプリを提供する。
from flask import Flask, Response, abort, jsonify, render_template_string
# Pillow はカメラの代わりとなる合成 JPEG を生成する。
from PIL import Image, ImageDraw, ImageFont

# MJPEG と証拠画像の横幅を固定して、どの PC でも軽量に表示できるようにする。
FRAME_WIDTH = 640
# MJPEG と証拠画像の高さを固定して、画面レイアウトを安定させる。
FRAME_HEIGHT = 400
# フレーム生成間隔は 10 fps 相当とし、開発 PC に過度な負荷をかけない。
FRAME_INTERVAL_SECONDS = 0.10


def utc_now() -> str:
    """現在時刻をタイムゾーン付き ISO 8601 文字列で返す。"""
    # UTC を使うと、別の地域で開いた場合も記録の比較が一貫する。
    return datetime.now(timezone.utc).isoformat()


def make_demo_frame(sequence: int, tracking: bool) -> bytes:
    """動く被写体と追跡枠を描いた、完全に合成の JPEG バイト列を返す。"""
    # 暗い背景を作り、本番 UI と近い視認性にする。
    image = Image.new("RGB", (FRAME_WIDTH, FRAME_HEIGHT), "#101722")
    # 描画オブジェクトを作り、図形と文字を画像へ追加できるようにする。
    draw = ImageDraw.Draw(image)
    # グリッドは、映像が実際のカメラ映像ではないことを視覚的に示す。
    for x in range(0, FRAME_WIDTH, 80):
        # 縦グリッドを低コントラストで描く。
        draw.line((x, 0, x, FRAME_HEIGHT), fill="#202d3f", width=1)
    # 横グリッドも同じ目的で描く。
    for y in range(0, FRAME_HEIGHT, 80):
        # 横グリッドを低コントラストで描く。
        draw.line((0, y, FRAME_WIDTH, y), fill="#202d3f", width=1)
    # 連続値を使って、対象が左右へ往復するような位置を計算する。
    phase = (sequence % 240) / 240.0
    # 0〜1〜0 の三角波へ変換し、端で自然に折り返すようにする。
    triangle = phase * 2 if phase < 0.5 else (1 - phase) * 2
    # 被写体の左上 X 座標を決める。
    object_x = int(60 + triangle * (FRAME_WIDTH - 200))
    # 被写体の左上 Y 座標を少し上下させる。
    object_y = int(150 + 35 * (1 if sequence % 80 < 40 else -1))
    # 合成被写体を鮮やかな色の円として描く。
    draw.ellipse((object_x, object_y, object_x + 70, object_y + 70), fill="#36d399", outline="#e8fff7", width=3)
    # 被写体の中央に DEMO ラベルを描き、実物と混同しないようにする。
    draw.text((object_x + 13, object_y + 26), "DEMO", fill="#0a1712")
    # 追跡中だけ、対象の周囲に追跡枠を描く。
    if tracking:
        # 本番の ROI を連想できる緑色の枠を表示する。
        draw.rectangle((object_x - 10, object_y - 10, object_x + 80, object_y + 80), outline="#4ade80", width=3)
        # 枠の上に状態名を表示する。
        draw.text((object_x - 10, object_y - 30), "TRACKING (SIMULATED)", fill="#86efac")
    # 上部の帯で、これはカメラ映像でないことを明確に示す。
    draw.rectangle((0, 0, FRAME_WIDTH, 32), fill="#7f1d1d")
    # 本文メッセージは証拠能力がないことを明示する。
    draw.text((12, 9), "LOCAL DEMO - synthetic video, not a camera", fill="white")
    # 画像を JPEG としてメモリへエンコードする。
    buffer = io.BytesIO()
    # 品質を固定して、毎回の画像サイズが極端に変化しないようにする。
    image.save(buffer, format="JPEG", quality=85)
    # Flask がそのまま返せる不変の bytes を取り出す。
    return buffer.getvalue()


class DemoState:
    """デモ用の追跡状態と模擬証拠を一か所で管理する。"""

    def __init__(self) -> None:
        # API とストリームで共有する可変状態を保護するロックを作る。
        self.lock = threading.Lock()
        # フレーム番号は映像中の被写体位置を進めるために使う。
        self.sequence = 0
        # 起動直後は追跡を開始していない安全な状態にする。
        self.tracking = False
        # デモは本番の ARM を模倣しないので、常に仮想 ARM 済みとして表示する。
        self.armed = True
        # メモリだけに保持する模擬証拠の辞書を作る。
        self.records: dict[str, dict] = {}

    def frame(self) -> bytes:
        """次の合成フレームを生成する。"""
        # 同時要求でフレーム番号や追跡状態が食い違わないようロックする。
        with self.lock:
            # 生成番号を一つ進めて映像を動かす。
            self.sequence += 1
            # 現在の番号と追跡状態をローカル変数へコピーする。
            sequence, tracking = self.sequence, self.tracking
        # 重い画像生成はロックの外で行い、他の API を待たせない。
        return make_demo_frame(sequence, tracking)

    def status(self) -> dict:
        """本番 API に似た、ただし明確にデモと分かる状態 JSON を作る。"""
        # 読み取り時もロックし、状態が途中で変わらないようにする。
        with self.lock:
            # UI が使う最小限の状態を返す。
            return {
                "mode": "demo",
                "state": "TRACKING" if self.tracking else "IDLE",
                "armed": self.armed,
                "tracking": self.tracking,
                "camera": "synthetic",
                "warning": "DEMO ONLY: no Raspberry Pi, no camera, and no C2PA signature",
                "evidence_count": len(self.records),
            }

    def start_tracking(self) -> dict:
        """模擬追跡を開始し、操作開始を示す模擬証拠を一件作る。"""
        # 状態を変更するのでロックする。
        with self.lock:
            # UI の追跡状態を有効にする。
            self.tracking = True
        # 操作イベントを後から説明できるよう、模擬証拠を保存する。
        return self.capture_evidence("demo_tracking_started")

    def stop_tracking(self) -> dict:
        """模擬追跡を停止し、停止イベントを示す模擬証拠を一件作る。"""
        # 状態を変更するのでロックする。
        with self.lock:
            # UI の追跡状態を無効にする。
            self.tracking = False
        # 停止操作を一覧に残すため、模擬証拠を保存する。
        return self.capture_evidence("demo_tracking_stopped")

    def capture_evidence(self, event: str) -> dict:
        """現在の合成フレームを使って、模擬証拠レコードを作る。"""
        # 現在の映像を JPEG として取得する。
        image_bytes = self.frame()
        # 画像識別用に SHA-256 を実際に計算する。
        image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        # UUID は推測されにくく、一覧から詳細へ移動する ID に向く。
        record_id = str(uuid.uuid4())
        # 表示・ソートの基準となる生成時刻を UTC で取得する。
        created_at = utc_now()
        # モデルから推論した情報ではなく、明示的に模擬 C2PA と定義する。
        provenance = {
            "verification": "SIMULATED — NOT C2PA VERIFIED",
            "reason": "This record is generated locally by demo_app.py and has no C2PA manifest or signature.",
            "manifest_title": "Local Tracker V2 demonstration",
            "generator": "tracker-v2-public-release/demo",
            "assertions": ["demo.synthetic_frame", "demo.not_for_evidentiary_use"],
        }
        # 本番に似た形のレコードを構成する。
        record = {
            "id": record_id,
            "created_at": created_at,
            "device_id": "demo-local-device",
            "event": event,
            "image_sha256": image_sha256,
            "image_bytes": len(image_bytes),
            "verified": False,
            "provenance": provenance,
            "image": image_bytes,
        }
        # 新しい証拠を一覧の先頭として保持する。
        with self.lock:
            # レコード本体を ID をキーとして保存する。
            self.records[record_id] = record
        # API が返す安全な公開表現へ変換して返す。
        return self.public_record(record)

    @staticmethod
    def public_record(record: dict) -> dict:
        """バイナリ画像を除いた、JSON 応答に安全なレコードを返す。"""
        # 画像以外だけをコピーして、JSON シリアライズ不能な bytes を除外する。
        return {key: value for key, value in record.items() if key != "image"}

    def list_records(self) -> list[dict]:
        """新しい順に、一覧用の模擬証拠レコードを返す。"""
        # 同時更新を避けるためロックを取得する。
        with self.lock:
            # 作成時刻の降順に並べ、各行から画像バイトを除く。
            return [self.public_record(record) for record in sorted(self.records.values(), key=lambda item: item["created_at"], reverse=True)]

    def get_record(self, record_id: str) -> dict | None:
        """ID が一致するレコードを返し、なければ None を返す。"""
        # 辞書読み取りもロック内で行う。
        with self.lock:
            # 呼び出し元が内容を変えないよう、浅いコピーを作る。
            record = self.records.get(record_id)
            # レコードがある場合だけコピーして返す。
            return dict(record) if record else None


def create_app() -> Flask:
    """テストからも利用できる Flask アプリケーションを組み立てる。"""
    # テンプレートを別途必要としない、小さな Flask アプリを作る。
    app = Flask(__name__)
    # アプリ単位の状態を作り、各ルートで共有する。
    state = DemoState()
    # テストが状態へ触れられるよう、明示的に extensions へ置く。
    app.extensions["demo_state"] = state

    @app.get("/")
    def index() -> str:
        """追跡操作と模擬証拠一覧を同じローカル画面で提供する。"""
        # 埋め込み HTML を返し、追加の Node.js ビルドを不要にする。
        return render_template_string(PAGE)

    @app.get("/stream.mjpg")
    def stream() -> Response:
        """合成 JPEG を連続して返す MJPEG エンドポイントを提供する。"""
        # ブラウザが扱える multipart MJPEG のジェネレーターを定義する。
        def frames():
            # クライアント接続中はフレームを繰り返し生成する。
            while True:
                # 次の合成フレームを取得する。
                frame = state.frame()
                # 各フレームを MJPEG の境界と content-type 付きで返す。
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
                # CPU 使用率を制限するため、次のフレームまで待つ。
                time.sleep(FRAME_INTERVAL_SECONDS)
        # 境界名を指定してブラウザに MJPEG として認識させる。
        return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.get("/api/status")
    def api_status():
        """現在の模擬状態を JSON で返す。"""
        # `jsonify` は適切な JSON content-type を付けて返す。
        return jsonify(state.status())

    @app.post("/api/track")
    def api_track():
        """追跡開始操作を受け付ける。"""
        # 追跡開始イベントの模擬証拠を含む結果を返す。
        return jsonify({"ok": True, "record": state.start_tracking()})

    @app.post("/api/stop")
    def api_stop():
        """追跡停止操作を受け付ける。"""
        # 停止イベントの模擬証拠を含む結果を返す。
        return jsonify({"ok": True, "record": state.stop_tracking()})

    @app.post("/api/capture")
    def api_capture():
        """手動の模擬撮影操作を受け付ける。"""
        # 操作理由を固定し、任意入力を保存しない。
        return jsonify({"ok": True, "record": state.capture_evidence("demo_manual_capture")})

    @app.get("/api/evidence")
    def api_evidence():
        """模擬証拠の新しい順の一覧を返す。"""
        # デモであることをレスポンス全体にも明示する。
        return jsonify({"demo": True, "warning": "Not signed C2PA evidence", "items": state.list_records()})

    @app.get("/api/evidence/<record_id>")
    def api_evidence_detail(record_id: str):
        """ID を指定して一件の模擬証拠を返す。"""
        # ID に対応するレコードを読み出す。
        record = state.get_record(record_id)
        # 存在しない ID には 404 を返す。
        if record is None:
            abort(404)
        # バイナリを除いた JSON 表現を返す。
        return jsonify({"demo": True, "item": state.public_record(record)})

    @app.get("/api/evidence/<record_id>/image")
    def api_evidence_image(record_id: str):
        """ID を指定して一件の模擬証拠画像を返す。"""
        # ID に対応するレコードを読み出す。
        record = state.get_record(record_id)
        # 存在しない ID には 404 を返す。
        if record is None:
            abort(404)
        # 保存済み JPEG を image/jpeg として返す。
        return Response(record["image"], mimetype="image/jpeg")

    # 作成済みのアプリをテストと CLI 起動の両方へ返す。
    return app


# HTML/CSS/JavaScript を一か所に置き、デモを `python demo_app.py` だけで動かす。
PAGE = r"""
<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tracker V2 — Local Demo</title>
<style>
body{margin:0;background:#0b1020;color:#e7edf8;font-family:system-ui,sans-serif}.wrap{max-width:980px;margin:auto;padding:22px}.warn{background:#7f1d1d;border:1px solid #ef4444;border-radius:10px;padding:12px}.grid{display:grid;grid-template-columns:1.3fr .7fr;gap:18px}@media(max-width:760px){.grid{grid-template-columns:1fr}}.card{background:#151d2d;border:1px solid #31405d;border-radius:12px;padding:15px;margin-top:16px}img{width:100%;border-radius:8px;background:#000}button{background:#36d399;border:0;border-radius:8px;padding:10px 14px;margin:4px;font-weight:700;cursor:pointer}button.stop{background:#fb7185}.record{border-top:1px solid #31405d;padding:10px 0}.bad{color:#fca5a5}.mono{font-family:ui-monospace,monospace;word-break:break-all;font-size:.85em}small{color:#aebbd0}</style></head>
<body><main class="wrap"><h1>Tracker V2 — Local Demo</h1><p class="warn"><strong>DEMO ONLY:</strong> 合成映像・合成追跡・模擬来歴です。Raspberry Pi、カメラ、C2PA署名、Cloudflare、実証拠は一切使いません。</p>
<div class="grid"><section class="card"><h2>合成ライブ映像</h2><img src="/stream.mjpg" alt="合成デモ映像"><p id="status">読み込み中…</p><button onclick="post('/api/track')">模擬追跡を開始</button><button class="stop" onclick="post('/api/stop')">模擬追跡を停止</button><button onclick="post('/api/capture')">模擬撮影</button></section>
<section class="card"><h2>模擬証拠</h2><p class="bad">全件が「署名なし・検証不可」です。</p><div id="records"></div></section></div></main>
<script>
async function post(path){await fetch(path,{method:'POST'});await refresh()}
function esc(v){const n=document.createElement('span');n.textContent=String(v);return n.innerHTML}
async function refresh(){const [s,e]=await Promise.all([fetch('/api/status').then(r=>r.json()),fetch('/api/evidence').then(r=>r.json())]);document.querySelector('#status').textContent=`状態: ${s.state} / ${s.camera} / 証拠 ${s.evidence_count} 件`;document.querySelector('#records').innerHTML=e.items.map(x=>`<article class="record"><strong>${esc(x.event)}</strong><br><small>${esc(x.created_at)}</small><br><span class="bad">${esc(x.provenance.verification)}</span><br><a href="/api/evidence/${encodeURIComponent(x.id)}/image" target="_blank">合成画像を開く</a><div class="mono">SHA-256: ${esc(x.image_sha256)}</div></article>`).join('')||'<small>まだ模擬証拠はありません。</small>'}
refresh();setInterval(refresh,1500)
</script></body></html>
"""


def main() -> None:
    """コマンドラインからローカル限定デモを起動する。"""
    # 起動オプションの説明を用意する。
    parser = argparse.ArgumentParser(description="Run the Tracker V2 local-only, hardware-free demo.")
    # 他の開発サーバーと衝突しにくいポートを指定できるようにする。
    parser.add_argument("--port", type=int, default=8088, help="localhost port to listen on (default: 8088)")
    # CLI 引数を解析する。
    args = parser.parse_args()
    # 127.0.0.1 にだけ bind し、意図せず LAN へ公開しない。
    create_app().run(host="127.0.0.1", port=args.port, debug=False)


# 直接実行時だけサーバーを起動し、テストで import したときは起動しない。
if __name__ == "__main__":
    # CLI エントリーポイントを呼ぶ。
    main()
