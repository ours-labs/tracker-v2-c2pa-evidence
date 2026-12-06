"""ローカルデモがハードウェアもネットワークも不要で動くことを確認するテスト。"""

# `unittest` は追加のテストフレームワークを要求しない標準ライブラリである。
import unittest

# テスト対象の Flask アプリを読み込む。
from demo_app import create_app


class DemoApiTest(unittest.TestCase):
    """模擬追跡と模擬証拠の API 契約を検査する。"""

    def setUp(self) -> None:
        """各テストで状態が独立した Flask テストクライアントを作る。"""
        # アプリを作り直すため、前のテストのレコードを引き継がない。
        self.app = create_app()
        # 実ポートを開かずに HTTP 要求を送れるテストクライアントを作る。
        self.client = self.app.test_client()

    def test_demo_starts_idle(self) -> None:
        """起動直後は安全な IDLE 状態であることを確認する。"""
        # 状態エンドポイントを呼ぶ。
        response = self.client.get("/api/status")
        # 正常応答であることを確認する。
        self.assertEqual(response.status_code, 200)
        # 合成カメラであることを確認する。
        self.assertEqual(response.get_json()["camera"], "synthetic")
        # 追跡はまだ開始されていないことを確認する。
        self.assertEqual(response.get_json()["state"], "IDLE")

    def test_tracking_creates_explicitly_unverified_record(self) -> None:
        """デモ記録が C2PA 検証済みと誤表示されないことを確認する。"""
        # 模擬追跡開始を実行する。
        response = self.client.post("/api/track")
        # 正常応答であることを確認する。
        self.assertEqual(response.status_code, 200)
        # 証拠一覧を読み出す。
        items = self.client.get("/api/evidence").get_json()["items"]
        # 一件の記録が作られていることを確認する。
        self.assertEqual(len(items), 1)
        # 署名済みと誤認させないフラグを確認する。
        self.assertFalse(items[0]["verified"])
        # 来歴説明にも模擬であることが含まれることを確認する。
        self.assertIn("SIMULATED", items[0]["provenance"]["verification"])

    def test_record_image_is_jpeg(self) -> None:
        """模擬証拠の画像エンドポイントが JPEG を返すことを確認する。"""
        # 先に記録を一件作る。
        record = self.client.post("/api/capture").get_json()["record"]
        # その画像を要求する。
        image = self.client.get(f"/api/evidence/{record['id']}/image")
        # 正常応答であることを確認する。
        self.assertEqual(image.status_code, 200)
        # MIME type が JPEG であることを確認する。
        self.assertEqual(image.mimetype, "image/jpeg")
        # JPEG の SOI マーカーがあることを確認する。
        self.assertTrue(image.data.startswith(b"\xff\xd8"))


# このファイルを直接実行した場合にもテストを実行できるようにする。
if __name__ == "__main__":
    # 詳細表示を有効にしてテストを起動する。
    unittest.main(verbosity=2)
