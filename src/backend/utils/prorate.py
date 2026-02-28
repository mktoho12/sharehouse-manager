"""
utils/prorate.py — 日割り家賃計算ユーティリティ

計算式:
  日割り家賃 = 月額家賃 ÷ 月の日数 × 対象日数（1 円未満切り捨て）

法令根拠:
  借地借家法に基づく賃料計算。端数処理は借主に有利（切り捨て）とする。

使用場面:
  - 入居月途中: 入居日〜月末 の日数で計算
  - 退去月途中: 月初〜退去日 の日数で計算
"""

import calendar
from datetime import date
from decimal import ROUND_DOWN, Decimal


def calculate_prorated_rent(
    monthly_rent: Decimal,
    days_in_month: int,
    target_days: int,
) -> Decimal:
    """
    日割り家賃を計算する（1 円未満切り捨て）。

    Args:
        monthly_rent:   月額家賃（円）
        days_in_month:  対象月の日数（28〜31）
        target_days:    入居・居住した日数

    Returns:
        日割り家賃（円、1 円未満切り捨て）

    Examples:
        >>> calculate_prorated_rent(Decimal("60000"), 30, 15)
        Decimal('30000')

        >>> calculate_prorated_rent(Decimal("60000"), 31, 16)
        Decimal('30967')
    """
    if days_in_month <= 0:
        raise ValueError(f"days_in_month は 1 以上でなければなりません: {days_in_month}")
    if target_days <= 0:
        return Decimal("0")
    if target_days >= days_in_month:
        return monthly_rent

    daily_rent = monthly_rent / Decimal(str(days_in_month))
    prorated = daily_rent * Decimal(str(target_days))
    return prorated.quantize(Decimal("1"), rounding=ROUND_DOWN)


def get_move_in_prorate_days(move_in_date: date) -> int:
    """
    入居日から月末までの日数を返す（入居日を含む）。

    Args:
        move_in_date: 入居日

    Returns:
        日割り対象日数
    """
    days_in_month = calendar.monthrange(move_in_date.year, move_in_date.month)[1]
    return days_in_month - move_in_date.day + 1


def get_move_out_prorate_days(move_out_date: date) -> int:
    """
    月初から退去日までの日数を返す（退去日を含む）。

    Args:
        move_out_date: 退去日

    Returns:
        日割り対象日数
    """
    return move_out_date.day


def calculate_move_in_billing(
    monthly_rent: Decimal,
    move_in_date: date,
) -> tuple[Decimal, bool, int]:
    """
    入居月の家賃請求額を計算する。

    Args:
        monthly_rent: 月額家賃（円）
        move_in_date: 入居日

    Returns:
        (請求額, 日割りフラグ, 日割り対象日数)
    """
    days_in_month = calendar.monthrange(move_in_date.year, move_in_date.month)[1]

    if move_in_date.day == 1:
        # 月初入居: 日割りなし
        return monthly_rent, False, days_in_month

    target_days = get_move_in_prorate_days(move_in_date)
    amount = calculate_prorated_rent(monthly_rent, days_in_month, target_days)
    return amount, True, target_days


def calculate_move_out_billing(
    monthly_rent: Decimal,
    move_out_date: date,
) -> tuple[Decimal, bool, int]:
    """
    退去月の家賃請求額を計算する。

    Args:
        monthly_rent:  月額家賃（円）
        move_out_date: 退去日

    Returns:
        (請求額, 日割りフラグ, 日割り対象日数)
    """
    days_in_month = calendar.monthrange(move_out_date.year, move_out_date.month)[1]

    if move_out_date.day == days_in_month:
        # 月末退去: 日割りなし（満月分）
        return monthly_rent, False, days_in_month

    target_days = get_move_out_prorate_days(move_out_date)
    amount = calculate_prorated_rent(monthly_rent, days_in_month, target_days)
    return amount, True, target_days
