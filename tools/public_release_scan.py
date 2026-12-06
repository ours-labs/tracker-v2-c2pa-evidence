"""公開用フォルダに実在の個人・ネットワーク情報や秘密ファイルがないか検査する。

この検査は機械的な第一関門であり、PASS だけで公開安全性を保証しない。必ず
SECURITY.md の目視確認も実行する。
"""

# `re` は既知の実在識別子・トークン形式を検索するために使う。
import re
# `sys` は問題がある場合に非ゼロ終了するために使う。
import sys
# `Path` は OS に依存しないファイル走査に使う。
from pathlib import Path

# このスクリプト自身の親フォルダから公開リポジトリの根を求める。
ROOT = Path(__file__).resolve().parents[1]

# 個人固有語は公開ソースへ書かず、無視対象のローカルファイルから読み込む。
PRIVATE_TERMS_FILE = ROOT / ".private-scan-terms"

# Git に入ると危険な拡張子と名前を定義する。
BLOCKED_NAMES = (
    ".env",
    "local.properties",
)

# 秘密値らしい代入だけを検出し、example のプレースホルダーは除外する。
SECRET_ASSIGNMENT = re.compile(
    r"(?:TOKEN|SECRET|PRIVATE_KEY|PASSWORD)\s*[=:]\s*['\"]?([A-Za-z0-9_\-]{20,})",
    re.IGNORECASE,
)


def is_binary(path: Path) -> bool:
    """バイナリをテキスト検索しないため、先頭に NUL があるか確認する。"""
    # 少量だけ読んで、大きな APK 等を全読みしない。
    sample = path.read_bytes()[:4096]
    # NUL があればバイナリとして扱う。
    return b"\0" in sample


def private_terms() -> tuple[str, ...]:
    """利用者がローカルだけで渡した識別子を読み込む。"""
    # ファイルがなければ、公開物に個人名を混ぜずに一般検査だけを実行する。
    if not PRIVATE_TERMS_FILE.is_file():
        return ()
    # 空行と `#` から始まる説明行を除いて、検索語だけを返す。
    return tuple(
        line.strip() for line in PRIVATE_TERMS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def scan_file(path: Path, terms: tuple[str, ...]) -> list[str]:
    """一ファイルの危険な名前・文字列・秘密形式を列挙する。"""
    # 検出結果を格納する配列を作る。
    findings: list[str] = []
    # リポジトリ相対パスを作り、出力から PC の絶対パスを除く。
    relative = path.relative_to(ROOT).as_posix()
    # `.env` や Android の local.properties は存在自体が公開事故になり得る。
    if path.name in BLOCKED_NAMES:
        findings.append(f"forbidden file name: {relative}")
    # 秘密鍵や画像、DB、ビルド成果物も公開対象ではない。
    if path.suffix.lower() in {".key", ".pem", ".p12", ".pfx", ".db", ".apk", ".aab"}:
        findings.append(f"forbidden file extension: {relative}")
    # バイナリは名前だけ確認して内容検索を終える。
    if is_binary(path):
        return findings
    # UTF-8 として読めない場合も、公開前に人が確認すべきため警告する。
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.append(f"non-UTF-8 text requires manual review: {relative}")
        return findings
    # ローカルだけで渡した固有文字列を一つずつ検索する。
    for blocked in terms:
        if blocked.lower() in text.lower():
            findings.append(f"blocked identifier '{blocked}' in {relative}")
    # 実トークンに見える長い値を検索する。
    for match in SECRET_ASSIGNMENT.finditer(text):
        # placeholder や example の説明は秘密値ではない。
        value = match.group(1).lower()
        if "replace-with" not in value and "example" not in value:
            findings.append(f"possible secret assignment in {relative}")
    # そのファイルの検出結果を返す。
    return findings


def main() -> int:
    """全ファイルを検査し、問題の有無を終了コードで返す。"""
    # 発見事項を一つの配列へ集める。
    findings: list[str] = []
    # 実在環境の識別子は公開ファイルに保存せず、ローカル入力から得る。
    terms = private_terms()
    # `.git` と仮想環境は公開ソースの検査対象から外す。
    ignored_parts = {".git", ".venv", "venv", "__pycache__", "build", ".gradle", ".gradle-ci", ".idea", ".kotlin"}
    # 再帰的にファイルを列挙する。
    for path in ROOT.rglob("*"):
        # ディレクトリは読み飛ばす。
        if not path.is_file():
            continue
        # 個人固有語を含むローカル入力ファイル自身は検索・公開の対象にしない。
        if path == PRIVATE_TERMS_FILE:
            continue
        # 無視対象のディレクトリ配下は走査しない。
        if any(part in ignored_parts for part in path.relative_to(ROOT).parts):
            continue
        # 各ファイルを検査した結果を追加する。
        findings.extend(scan_file(path, terms))
    # 問題があれば、公開を止められるよう詳細と FAIL を表示する。
    if findings:
        for finding in findings:
            print(f"FAIL: {finding}")
        return 1
    # 問題がなければ、目視確認がまだ必要であることを明示する。
    print("PASS: no configured identifiers or obvious secret files were found.")
    if not terms:
        print("WARNING: .private-scan-terms was not present; run the personalised scan before publishing.")
    print("Manual review is still required before making the repository public.")
    return 0


# 直接実行したときだけ終了コードを OS へ返す。
if __name__ == "__main__":
    # 検査結果をプロセス終了コードに変換する。
    raise SystemExit(main())
