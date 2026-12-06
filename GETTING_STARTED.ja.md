# 日本語の導入案内

## ハードウェア不要のデモ

Python 3.11以降を用意します。repository直下で `python -m venv .venv` を実行し、PowerShellなら `.\.venv\Scripts\Activate.ps1`、Linux/macOSなら `source .venv/bin/activate` で有効化します。

```sh
python -m pip install -r demo/requirements.txt
python demo/demo_app.py
```

同じPCの <http://127.0.0.1:8088> で「模擬追跡を開始」「模擬撮影」を試します。`Ctrl+C` で終了します。記録は再起動すると消えます。署名と実機追跡は模擬です。[詳しいデモ手順](demo/README.ja.md)

## Raspberry Pi・証拠サーバ・Android

1. [追跡ノードの導入](docs/01_PRODUCTION_EDGE_SETUP.md)で64-bit OS、カメラ、PCA9685、別系統のサーボ電源を用意します。サーボ電源を切って仮想環境、依存、`--mode mock` を確認します。設定の可動域は例なので、自分の機構で測定し直してください。
2. `.env.example`を`.env`へコピーし、`TRACKER_V2_API_TOKEN`に新規の十分長いランダム値を設定します。`.env`はGitへ追加しません。認証・LAN制限を確認してからhardwareモードへ進みます。
3. [証拠サーバの導入](docs/02_EVIDENCE_SERVER_SETUP.md)で別のLinux環境へ配置します。送信用と閲覧用に別トークンを発行し、信頼アンカーを設定します。サーバはloopbackで起動し、`/health`を確認します。署名用秘密鍵は追跡ノード側で管理します。
4. [Androidの導入](docs/03_ANDROID_SETUP.md)に従い、JDK 17とAndroid SDKを用意して`production/android`を開きます。追跡用トークンと証拠閲覧用トークンを使い分けます。
5. 外部経由の接続が必要なら[Cloudflareの案内](docs/04_CLOUDFLARE_ACCESS_SETUP.md)を参照し、送信用と閲覧用を分離します。

操作中は指・ケーブル・障害物を機構から離し、電源を直ちに切れる状態で可動域を確認します。自動テストと実機試験の範囲は[CI案内](docs/08_GITHUB_ACTIONS.md)を参照してください。

[日本語概要](README.ja.md)・[English](README.md)
