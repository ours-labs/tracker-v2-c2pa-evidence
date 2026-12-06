from __future__ import annotations
import argparse
import os
from pathlib import Path
from tracker_v2.api import create_app
from tracker_v2.config import load_config
ROOT = Path(__file__).resolve().parent
def load_environment(path: Path) -> None:
    """systemd以外の手動起動でも、権限600の.envを読み込めるようにする。"""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip("'\""))
def main() -> None:
    load_environment(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Tracker V2 server")
    parser.add_argument("--mode", choices=("mock", "hardware"), default="mock")
    parser.add_argument("--allow-unauthenticated", action="store_true",
                        help="hardwareモードでAPIトークン未設定を明示的に許可")
    args = parser.parse_args()
    cfg = load_config(ROOT / "config.json")
    token = os.environ.get(cfg.security.api_token_env, "")
    if args.mode == "hardware" and not token and not args.allow_unauthenticated:
        raise SystemExit(
            f"hardwareモードでは環境変数{cfg.security.api_token_env}を設定してください。"
        )
    app = create_app(ROOT, mode=args.mode, start_engine=True)
    engine = app.config["TRACKER_ENGINE"]
    try:
        app.run(host=cfg.server.host, port=cfg.server.port,
                threaded=True, use_reloader=False)
    finally:
        engine.close()
if __name__ == "__main__":
    main()
