"""
utils/security.py — パスワードハッシュ・セキュリティユーティリティ

使用ライブラリ: bcrypt
法令根拠: 個人情報保護法（安全管理措置）
"""

import secrets
import bcrypt


def hash_password(plain: str) -> str:
    """
    平文パスワードを bcrypt ハッシュに変換する。

    Args:
        plain: 平文パスワード

    Returns:
        bcrypt ハッシュ文字列（60 バイト）
    """
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """
    平文パスワードと bcrypt ハッシュを比較検証する。
    タイミング攻撃対策: 常に一定時間で処理（bcrypt が内部で対応）。

    Args:
        plain: 平文パスワード
        hashed: bcrypt ハッシュ

    Returns:
        一致する場合 True
    """
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def generate_token(length: int = 32) -> str:
    """
    暗号論的に安全なランダムトークンを生成する（セッション ID・CSRF トークン用）。

    Args:
        length: トークンのバイト長（デフォルト 32 バイト = 64 文字の hex 文字列）

    Returns:
        hex 形式のランダムトークン文字列
    """
    return secrets.token_hex(length)


def safe_compare(a: str, b: str) -> bool:
    """
    タイミング攻撃に耐性のある文字列比較（CSRF トークン検証等）。

    Args:
        a, b: 比較する文字列

    Returns:
        一致する場合 True
    """
    return secrets.compare_digest(a, b)
