# ローカル合成デモ

[English](README.md)

Python 3.11以降が必要です。初回の依存取得後は外部ネットワークなしで実行できます。Raspberry Pi、C2PA SDK、証明書、Androidの準備は不要です。

repository直下で `python -m venv .venv` を実行し、PowerShellなら `.\.venv\Scripts\Activate.ps1`、Linux/macOSなら `source .venv/bin/activate` で有効化します。

```sh
python -m pip install -r demo/requirements.txt
cd demo
python -m unittest -v test_demo.py
python demo_app.py
```

同じPCで <http://127.0.0.1:8088> を開きます。「模擬追跡を開始」で合成追跡を開始し、「模擬撮影」で記録を追加します。「模擬追跡を停止」で追跡を止め、端末の`Ctrl+C`でサーバを終了します。

待ち受け先はloopbackのみで、記録は終了すると消えます。映像・位置・来歴は合成データです。JPEGのhashは実計算ですが、C2PA署名は付いていません。

[日本語概要](../README.ja.md)
