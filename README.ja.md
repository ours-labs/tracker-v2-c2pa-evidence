# Tracker V2 — C2PA Evidence Workflow

[English](README.md)

パンチルト式カメラの追跡、C2PA署名付き画像の保管・再検証、Androidでの閲覧を組み合わせた、学習・評価向けの実験的なシステムです。ハードウェア不要のローカルデモを併設します。

| 構成 | 用途 | 主な前提 |
|---|---|---|
| `demo/` | 合成映像・模擬追跡・模擬記録の表示 | Python 3.11以降 |
| `production/edge/` | カメラ追跡・サーボ制御・署名画像の送信 | Raspberry Pi、カメラ、PCA9685、可動域の調整 |
| `production/evidence-server/` | 来歴検証・保管・閲覧API | Linux、信頼アンカー、送信用と閲覧用の別トークン |
| `production/android/` | 追跡操作と記録閲覧 | Android 9以降。ビルドにはAndroid SDK・JDK 17 |

## 最初に試す

repository直下で `python -m venv .venv` を実行します。Windows PowerShellでは `.\.venv\Scripts\Activate.ps1`、Linux/macOSでは `source .venv/bin/activate` で有効化します。

```sh
python -m pip install -r demo/requirements.txt
python demo/demo_app.py
```

同じPCで <http://127.0.0.1:8088> を開きます。デモの記録はメモリ上にあり、終了すると消えます。初回のパッケージ取得後は外部ネットワークなしで実行できます。

[日本語の導入案内](GETTING_STARTED.ja.md)と[デモ手順](demo/README.ja.md)に、起動・操作・終了、実機版の導入入口を示しています。

## 実機と検証の範囲

実機設定に含まれるサーボ値は例です。初回はサーボ電源を切り、カメラとAPIを確認し、自分の機構の安全な可動域を測定してからARMします。hardwareモードはLANで待ち受け、既定でAPIトークンを要求します。ファイアウォールも設定してください。

自動テストは模擬ハードウェアとAPIを扱います。署名試験は一時CA・署名証明書・合成JPEGを各テストで生成し、署名・信頼確認・保存・重複送信・再検証と改ざん/未信頼データの拒否を確認します。実機の安全性、特定Android端末、実運用環境の検証とは区別してください。デモは `SIMULATED — NOT C2PA VERIFIED` を表示し、合成画像のSHA-256を記録します。署名した画像の検証は信頼アンカーに依存し、描写された現実の正しさを保証しません。

## ライセンスと任意クレジット

Copyright (c) 2026 kazuki1729。独自コードは[MIT License](LICENSE)です。同梱Gradle Wrapperと外部依存の扱いは[第三者表示](THIRD_PARTY_NOTICES.md)を参照してください。

保守は[kazuki1729](https://github.com/kazuki1729) / [OursLab](https://github.com/ours-labs)です。再利用する製品や文書に `Tracker V2 — kazuki1729 / OursLab — https://github.com/ours-labs/tracker-v2-c2pa-evidence` と掲載いただけると幸いです。掲載は任意で、MITに追加条件を設けるものではありません。
