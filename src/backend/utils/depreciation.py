"""
utils/depreciation.py — 減価償却計算ユーティリティ（定額法）

法令根拠:
  - 所得税法施行令 第 120 条（減価償却資産の償却の方法）
  - 所得税法施行令 第 120 条の 2（定額法の計算）
  - 減価償却資産の耐用年数等に関する省令 別表第一
  - 最終年度: 帳簿価額が 1 円になるよう調整（備忘価額）

計算式:
  償却率 = 1 ÷ 耐用年数（小数点以下 3 位、端数切り捨て）
  年間償却費 = 取得価格（建物のみ）× 償却率（1 円未満切り捨て）
  初年度 = 年間償却費 × 取得月から 12 月までの月数 ÷ 12（端数切り捨て）
  最終年度 = 帳簿価額 - 1 円（備忘価額）
"""

from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_DOWN, Decimal
from typing import List, TypedDict


class DepreciationRecord(TypedDict):
    fiscal_year: int
    depreciation_amount: Decimal
    book_value_start: Decimal
    book_value_end: Decimal
    is_final_year: bool


def get_depreciation_rate(useful_life_years: int) -> Decimal:
    """
    定額法の償却率を計算する（小数点以下 3 位、端数切り捨て）。

    根拠: 減価償却資産の耐用年数等に関する省令 別表第九

    Args:
        useful_life_years: 法定耐用年数

    Returns:
        償却率（例: 22 年 → 0.045）
    """
    if useful_life_years <= 0:
        raise ValueError(f"耐用年数は 1 以上でなければなりません: {useful_life_years}")
    rate = Decimal(1) / Decimal(useful_life_years)
    return rate.quantize(Decimal("0.001"), rounding=ROUND_DOWN)


def calculate_depreciation_schedule(
    purchase_price: Decimal,
    land_price: Decimal,
    useful_life_years: int,
    purchase_date: date,
) -> List[DepreciationRecord]:
    """
    定額法による全年度の減価償却スケジュールを計算する。

    Args:
        purchase_price:    取得価格（建物 + 土地）
        land_price:        土地取得価格（償却対象外）
        useful_life_years: 法定耐用年数
        purchase_date:     取得日

    Returns:
        各年度の償却レコードのリスト（取得年 〜 償却完了年）

    Notes:
        - 初年度: 取得月から 12 月までの月数に応じて月割り
        - 通常年: purchase_price × 償却率
        - 最終年: book_value - 1（備忘価額）
        - 帳簿価額が 1 円に達した時点で終了
    """
    depreciable_cost = purchase_price - land_price
    if depreciable_cost <= 0:
        return []  # 土地価格 >= 取得価格の場合は償却なし

    rate = get_depreciation_rate(useful_life_years)
    full_year_amount = (depreciable_cost * rate).quantize(Decimal("1"), rounding=ROUND_DOWN)

    if full_year_amount <= 0:
        return []  # 年間償却費が 0 の場合はスケジュールなし

    records: List[DepreciationRecord] = []
    book_value = depreciable_cost  # 期首帳簿価額（初年度 = 取得価格 - 土地価格）

    start_year = purchase_date.year

    for year_offset in range(useful_life_years + 5):  # 余裕を持ったループ
        fiscal_year = start_year + year_offset
        book_value_start = book_value

        if book_value_start <= Decimal("1"):
            break  # 帳簿価額が 1 円以下なら終了

        # 初年度: 月割り計算（取得月〜12月）
        if year_offset == 0:
            months_in_service = 13 - purchase_date.month  # 取得月を含む残月数
            annual_amount = (full_year_amount * months_in_service / 12).quantize(
                Decimal("1"), rounding=ROUND_DOWN
            )
        else:
            annual_amount = full_year_amount

        # 最終年度チェック: 償却後の帳簿価額が 1 円になるよう調整
        remaining = book_value_start - Decimal("1")
        if annual_amount >= remaining:
            # 最終年度
            annual_amount = remaining
            book_value_end = Decimal("1")
            is_final = True
        else:
            book_value_end = book_value_start - annual_amount
            is_final = False

        records.append(DepreciationRecord(
            fiscal_year=fiscal_year,
            depreciation_amount=annual_amount,
            book_value_start=book_value_start,
            book_value_end=book_value_end,
            is_final_year=is_final,
        ))

        book_value = book_value_end

        if is_final:
            break

    return records


def get_current_book_value(
    purchase_price: Decimal,
    land_price: Decimal,
    useful_life_years: int,
    purchase_date: date,
    as_of_year: int,
) -> Decimal:
    """
    指定年度末の帳簿価額を計算する。

    Args:
        as_of_year: 帳簿価額を確認したい年度（その年の期末価額）

    Returns:
        帳簿価額（円）
    """
    schedules = calculate_depreciation_schedule(
        purchase_price=purchase_price,
        land_price=land_price,
        useful_life_years=useful_life_years,
        purchase_date=purchase_date,
    )

    book_value = purchase_price - land_price  # 初期値
    for sched in schedules:
        if sched["fiscal_year"] <= as_of_year:
            book_value = sched["book_value_end"]
        else:
            break

    return book_value


# 法定耐用年数テーブル（所得税法施行令別表第一）
USEFUL_LIFE_TABLE: dict = {
    "wood":           22,  # 木造
    "light_steel_s":  19,  # 軽量鉄骨（3mm 以下）
    "light_steel_m":  27,  # 軽量鉄骨（3mm 超 4mm 以下）
    "steel":          34,  # 重量鉄骨造
    "rc":             47,  # 鉄筋コンクリート造
    "src":            47,  # 鉄骨鉄筋コンクリート造
}
