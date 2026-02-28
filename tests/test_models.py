"""
test_models.py — モデル・計算ロジックのユニットテスト

テスト対象:
  1. utils/depreciation.py  — 定額法による減価償却計算
  2. utils/prorate.py       — 日割り家賃計算
  3. utils/security.py      — パスワードハッシュ・セキュリティユーティリティ
  4. models.py              — ORM モデルのプロパティ・制約

テスト方針:
  - 業務ロジック（特に計算系）を重点的にカバー
  - 日本税法（所得税法施行令第120条）に基づく端数処理を厳密に検証
  - 境界値（月初/月末/うるう年/耐用年数1年等）を網羅
"""

import calendar
from datetime import date, datetime, timedelta
from decimal import ROUND_DOWN, Decimal

import pytest


# =============================================================================
#  1. 減価償却計算テスト
# =============================================================================


class TestGetDepreciationRate:
    """get_depreciation_rate — 定額法償却率計算テスト"""

    def test_wood_22years(self):
        """D-01: 木造22年 → 償却率 0.045 (1/22=0.045454... → 切り捨て)"""
        from src.backend.utils.depreciation import get_depreciation_rate
        rate = get_depreciation_rate(22)
        assert rate == Decimal("0.045")

    def test_rc_47years(self):
        """D-02: RC造47年 → 償却率 0.021 (1/47=0.02127... → 切り捨て)"""
        from src.backend.utils.depreciation import get_depreciation_rate
        rate = get_depreciation_rate(47)
        assert rate == Decimal("0.021")

    def test_steel_34years(self):
        """D-11: 重量鉄骨34年 → 償却率 0.029"""
        from src.backend.utils.depreciation import get_depreciation_rate
        rate = get_depreciation_rate(34)
        assert rate == Decimal("0.029")

    def test_light_steel_s_19years(self):
        """D-11: 軽量鉄骨19年 → 償却率 0.052"""
        from src.backend.utils.depreciation import get_depreciation_rate
        rate = get_depreciation_rate(19)
        assert rate == Decimal("0.052")

    def test_light_steel_m_27years(self):
        """D-11: 軽量鉄骨27年 → 償却率 0.037"""
        from src.backend.utils.depreciation import get_depreciation_rate
        rate = get_depreciation_rate(27)
        assert rate == Decimal("0.037")

    def test_1_year(self):
        """D-08: 耐用年数1年 → 償却率 1.000"""
        from src.backend.utils.depreciation import get_depreciation_rate
        rate = get_depreciation_rate(1)
        assert rate == Decimal("1.000")

    def test_zero_years_raises_error(self):
        """D-06: 耐用年数0は ValueError"""
        from src.backend.utils.depreciation import get_depreciation_rate
        with pytest.raises(ValueError, match="耐用年数は 1 以上"):
            get_depreciation_rate(0)

    def test_negative_years_raises_error(self):
        """D-06: 耐用年数-1は ValueError"""
        from src.backend.utils.depreciation import get_depreciation_rate
        with pytest.raises(ValueError):
            get_depreciation_rate(-1)

    def test_rate_truncated_not_rounded(self):
        """償却率は切り捨て（四捨五入しない）"""
        from src.backend.utils.depreciation import get_depreciation_rate
        # 1/3 = 0.333333... → 0.333 (切り捨て)
        rate = get_depreciation_rate(3)
        assert rate == Decimal("0.333")


class TestCalculateDepreciationSchedule:
    """calculate_depreciation_schedule — 全年度スケジュール計算テスト"""

    def _make_schedule(
        self,
        purchase_price: int,
        land_price: int,
        useful_life_years: int,
        purchase_date: date,
    ):
        from src.backend.utils.depreciation import calculate_depreciation_schedule
        return calculate_depreciation_schedule(
            purchase_price=Decimal(str(purchase_price)),
            land_price=Decimal(str(land_price)),
            useful_life_years=useful_life_years,
            purchase_date=purchase_date,
        )

    def test_basic_wood_schedule(self):
        """D-01: 木造22年・5000万円（土地2000万円）・1月取得のスケジュール"""
        schedules = self._make_schedule(
            purchase_price=50_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        assert len(schedules) > 0
        first = schedules[0]
        # 初年度: 償却対象額3000万円 × 0.045 = 1,350,000円
        # 1月取得(月割なし) → 1,350,000円
        assert first["fiscal_year"] == 2020
        assert first["depreciation_amount"] == Decimal("1350000")
        assert first["book_value_start"] == Decimal("30000000")
        assert first["book_value_end"] == Decimal("28650000")
        assert first["is_final_year"] is False

    def test_first_year_monthly_proration_april(self):
        """D-03: 4月取得 → 初年度は 9ヶ月分（4〜12月）"""
        schedules = self._make_schedule(
            purchase_price=50_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 4, 1),
        )
        first = schedules[0]
        # 年間償却費 = 30,000,000 × 0.045 = 1,350,000
        # 初年度 = 1,350,000 × 9/12 = 1,012,500
        assert first["fiscal_year"] == 2020
        assert first["depreciation_amount"] == Decimal("1012500")

    def test_first_year_monthly_proration_august(self):
        """D-03: 8月取得 → 初年度は5ヶ月分（8〜12月）"""
        schedules = self._make_schedule(
            purchase_price=50_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 8, 1),
        )
        first = schedules[0]
        # 年間償却費 = 1,350,000
        # 初年度 = 1,350,000 × 5/12 = 562,500 (切り捨て)
        assert first["fiscal_year"] == 2020
        assert first["depreciation_amount"] == Decimal("562500")

    def test_first_year_december_acquisition(self):
        """12月取得 → 初年度は1ヶ月分"""
        schedules = self._make_schedule(
            purchase_price=50_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 12, 1),
        )
        first = schedules[0]
        # 1,350,000 × 1/12 = 112,500
        assert first["depreciation_amount"] == Decimal("112500")

    def test_final_year_book_value_is_one_yen(self):
        """D-04: 最終年度の帳簿価額が1円（備忘価額）"""
        schedules = self._make_schedule(
            purchase_price=50_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        final = schedules[-1]
        assert final["is_final_year"] is True
        assert final["book_value_end"] == Decimal("1")

    def test_book_value_continuity(self):
        """帳簿価額が連続していること（book_value_end == 次年 book_value_start）"""
        schedules = self._make_schedule(
            purchase_price=50_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        for i in range(len(schedules) - 1):
            current_end = schedules[i]["book_value_end"]
            next_start = schedules[i + 1]["book_value_start"]
            assert current_end == next_start, (
                f"年度 {schedules[i]['fiscal_year']} の期末帳簿価額 "
                f"({current_end}) と次年度期首 ({next_start}) が一致しない"
            )

    def test_total_depreciation_equals_depreciable_cost_minus_one_yen(self):
        """D-07: 全年度の償却費合計 = 償却対象額 - 1円（備忘価額）"""
        from src.backend.utils.depreciation import calculate_depreciation_schedule
        purchase_price = Decimal("50000000")
        land_price = Decimal("20000000")
        schedules = self._make_schedule(50_000_000, 20_000_000, 22, date(2020, 1, 1))
        total_dep = sum(s["depreciation_amount"] for s in schedules)
        depreciable_cost = purchase_price - land_price  # 3000万
        expected = depreciable_cost - Decimal("1")  # 29,999,999
        assert total_dep == expected

    def test_no_land_price(self):
        """土地価格なし（全額が償却対象）"""
        schedules = self._make_schedule(
            purchase_price=10_000_000,
            land_price=0,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        first = schedules[0]
        # 10,000,000 × 0.045 = 450,000
        assert first["depreciation_amount"] == Decimal("450000")
        assert first["book_value_start"] == Decimal("10000000")

    def test_land_price_equals_purchase_price_returns_empty(self):
        """D-09: 土地価格 = 取得価格 → 空スケジュール"""
        schedules = self._make_schedule(
            purchase_price=20_000_000,
            land_price=20_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        assert schedules == []

    def test_land_price_exceeds_purchase_price_returns_empty(self):
        """D-05: 土地価格 > 取得価格 → 空スケジュール"""
        schedules = self._make_schedule(
            purchase_price=10_000_000,
            land_price=15_000_000,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        assert schedules == []

    def test_useful_life_1_year(self):
        """D-08: 耐用年数1年のスケジュール（初年度で完結）"""
        schedules = self._make_schedule(
            purchase_price=1_000_000,
            land_price=0,
            useful_life_years=1,
            purchase_date=date(2020, 1, 1),
        )
        # 1年で完全償却（備忘価額1円）
        assert len(schedules) >= 1
        final = schedules[-1]
        assert final["is_final_year"] is True
        assert final["book_value_end"] == Decimal("1")

    def test_fiscal_years_are_consecutive(self):
        """各年度のfiscal_yearが連続していること"""
        schedules = self._make_schedule(
            purchase_price=10_000_000,
            land_price=0,
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        for i in range(len(schedules) - 1):
            assert schedules[i + 1]["fiscal_year"] == schedules[i]["fiscal_year"] + 1

    def test_small_purchase_price(self):
        """少額の取得価格（100万円）でも正常動作"""
        schedules = self._make_schedule(
            purchase_price=1_000_000,
            land_price=0,
            useful_life_years=22,
            purchase_date=date(2020, 6, 1),
        )
        assert len(schedules) > 0
        # 初年度: 1,000,000 × 0.045 × 7/12 = 26,250
        first = schedules[0]
        assert first["depreciation_amount"] == Decimal("26250")


class TestGetCurrentBookValue:
    """get_current_book_value — 指定年度末の帳簿価額取得テスト"""

    def test_book_value_at_acquisition_year(self):
        """D-10: 取得年度末の帳簿価額"""
        from src.backend.utils.depreciation import get_current_book_value
        bv = get_current_book_value(
            purchase_price=Decimal("50000000"),
            land_price=Decimal("20000000"),
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
            as_of_year=2020,
        )
        # 3000万 - 135万 = 2865万
        assert bv == Decimal("28650000")

    def test_book_value_before_acquisition(self):
        """取得前の年度は初期値（償却対象額）を返す"""
        from src.backend.utils.depreciation import get_current_book_value
        bv = get_current_book_value(
            purchase_price=Decimal("50000000"),
            land_price=Decimal("20000000"),
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
            as_of_year=2019,
        )
        assert bv == Decimal("30000000")

    def test_book_value_after_full_depreciation(self):
        """D-10: 償却完了後の帳簿価額は1円"""
        from src.backend.utils.depreciation import get_current_book_value
        bv = get_current_book_value(
            purchase_price=Decimal("50000000"),
            land_price=Decimal("20000000"),
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
            as_of_year=2050,
        )
        assert bv == Decimal("1")


# =============================================================================
#  2. 日割り家賃計算テスト
# =============================================================================


class TestCalculateProratedRent:
    """calculate_prorated_rent — 日割り家賃計算テスト"""

    def _calc(self, monthly_rent: int, days_in_month: int, target_days: int) -> Decimal:
        from src.backend.utils.prorate import calculate_prorated_rent
        return calculate_prorated_rent(
            monthly_rent=Decimal(str(monthly_rent)),
            days_in_month=days_in_month,
            target_days=target_days,
        )

    def test_p01_full_month(self):
        """P-01: target_days == days_in_month → 満月分"""
        result = self._calc(60000, 30, 30)
        assert result == Decimal("60000")

    def test_p02_half_month_30_days(self):
        """P-02: 30日月の15日分 → 30,000円"""
        result = self._calc(60000, 30, 15)
        assert result == Decimal("30000")

    def test_p02_half_month_31_days(self):
        """P-02: 31日月の16日分 → 60000×16/31 = 30967.7... → 30,967円（切り捨て）"""
        result = self._calc(60000, 31, 16)
        assert result == Decimal("30967")

    def test_p03_last_day_only(self):
        """P-03: 月最終日のみ（1日分/30日月） → 2,000円"""
        result = self._calc(60000, 30, 1)
        assert result == Decimal("2000")

    def test_p04_february_28_days(self):
        """P-04: 2月（28日）の14日分 → 60000×14/28 = 30,000円"""
        result = self._calc(60000, 28, 14)
        assert result == Decimal("30000")

    def test_p05_february_29_days_leap_year(self):
        """P-05: うるう年2月（29日）の15日分 → 60000×15/29 = 31034.4... → 31,034円"""
        result = self._calc(60000, 29, 15)
        assert result == Decimal("31034")

    def test_p06_january_31_days(self):
        """P-06: 31日月（1月）の20日分 → 60000×20/31 = 38709.6... → 38,709円"""
        result = self._calc(60000, 31, 20)
        assert result == Decimal("38709")

    def test_p09_truncation_not_rounding(self):
        """P-09: 1円未満切り捨て（四捨五入しない）"""
        # 60000 × 1/30 = 2000.0 (端数なし)
        result = self._calc(60000, 30, 1)
        assert result == Decimal("2000")
        # 50001 × 1/30 = 1666.7 → 1666（切り捨て）
        result2 = self._calc(50001, 30, 1)
        assert result2 == Decimal("1666")

    def test_p10_zero_days_in_month_raises(self):
        """P-10: days_in_month=0 → ValueError"""
        from src.backend.utils.prorate import calculate_prorated_rent
        with pytest.raises(ValueError, match="days_in_month"):
            calculate_prorated_rent(
                monthly_rent=Decimal("60000"),
                days_in_month=0,
                target_days=15,
            )

    def test_p11_zero_target_days(self):
        """P-11: target_days=0 → 0円"""
        result = self._calc(60000, 30, 0)
        assert result == Decimal("0")

    def test_p12_target_days_exceeds_month(self):
        """P-12: target_days > days_in_month → 満月分を返す"""
        result = self._calc(60000, 30, 31)
        assert result == Decimal("60000")

    def test_p13_high_rent_truncation(self):
        """P-13: 高額家賃100万円 × 1/31 = 32,258.06... → 32,258円"""
        result = self._calc(1_000_000, 31, 1)
        assert result == Decimal("32258")

    def test_negative_days_in_month_raises(self):
        """days_in_month 負数 → ValueError"""
        from src.backend.utils.prorate import calculate_prorated_rent
        with pytest.raises(ValueError):
            calculate_prorated_rent(
                monthly_rent=Decimal("60000"),
                days_in_month=-1,
                target_days=15,
            )


class TestGetMoveInProrateDays:
    """get_move_in_prorate_days — 入居日から月末までの日数テスト"""

    def test_first_day_of_month(self):
        """月初入居: 1日 → その月の全日数"""
        from src.backend.utils.prorate import get_move_in_prorate_days
        d = date(2025, 1, 1)
        assert get_move_in_prorate_days(d) == 31

    def test_middle_of_month(self):
        """月中入居: 15日 → 15〜31 = 17日"""
        from src.backend.utils.prorate import get_move_in_prorate_days
        d = date(2025, 1, 15)
        assert get_move_in_prorate_days(d) == 17

    def test_last_day_of_month(self):
        """月末入居: 31日 → 1日のみ"""
        from src.backend.utils.prorate import get_move_in_prorate_days
        d = date(2025, 1, 31)
        assert get_move_in_prorate_days(d) == 1

    def test_february_leap_year(self):
        """うるう年2月1日入居 → 29日"""
        from src.backend.utils.prorate import get_move_in_prorate_days
        d = date(2024, 2, 1)
        assert get_move_in_prorate_days(d) == 29

    def test_february_non_leap_year(self):
        """平年2月1日入居 → 28日"""
        from src.backend.utils.prorate import get_move_in_prorate_days
        d = date(2025, 2, 1)
        assert get_move_in_prorate_days(d) == 28


class TestGetMoveOutProrateDays:
    """get_move_out_prorate_days — 月初から退去日までの日数テスト"""

    def test_first_day_move_out(self):
        """1日退去 → 1日分"""
        from src.backend.utils.prorate import get_move_out_prorate_days
        d = date(2025, 1, 1)
        assert get_move_out_prorate_days(d) == 1

    def test_middle_of_month_move_out(self):
        """15日退去 → 15日分"""
        from src.backend.utils.prorate import get_move_out_prorate_days
        d = date(2025, 1, 15)
        assert get_move_out_prorate_days(d) == 15

    def test_last_day_move_out(self):
        """月末退去 → その月の全日数"""
        from src.backend.utils.prorate import get_move_out_prorate_days
        d = date(2025, 1, 31)
        assert get_move_out_prorate_days(d) == 31


class TestCalculateMoveInBilling:
    """calculate_move_in_billing — 入居月の請求計算テスト"""

    def _calc(self, monthly_rent: int, move_in_date: date):
        from src.backend.utils.prorate import calculate_move_in_billing
        return calculate_move_in_billing(
            monthly_rent=Decimal(str(monthly_rent)),
            move_in_date=move_in_date,
        )

    def test_first_day_not_prorated(self):
        """P-01: 月初（1日）入居 → 日割りなし"""
        amount, is_prorated, days = self._calc(60000, date(2025, 1, 1))
        assert amount == Decimal("60000")
        assert is_prorated is False

    def test_mid_month_prorated(self):
        """P-02: 月途中（15日）入居 → 日割りあり"""
        amount, is_prorated, days = self._calc(60000, date(2025, 1, 15))
        assert is_prorated is True
        assert days == 17  # 31 - 15 + 1
        # 60000 × 17/31 = 32,903.2... → 32,903
        assert amount == Decimal("32903")

    def test_last_day_prorated(self):
        """P-03: 月最終日（31日）入居 → 1日分のみ"""
        amount, is_prorated, days = self._calc(60000, date(2025, 1, 31))
        assert is_prorated is True
        assert days == 1
        # 60000 × 1/31 = 1,935.4... → 1,935
        assert amount == Decimal("1935")

    def test_february_leap_mid_month(self):
        """P-05: うるう年2月15日入居"""
        amount, is_prorated, days = self._calc(60000, date(2024, 2, 15))
        assert is_prorated is True
        assert days == 15  # 29 - 15 + 1
        # 60000 × 15/29 = 31,034.4... → 31,034
        assert amount == Decimal("31034")


class TestCalculateMoveOutBilling:
    """calculate_move_out_billing — 退去月の請求計算テスト"""

    def _calc(self, monthly_rent: int, move_out_date: date):
        from src.backend.utils.prorate import calculate_move_out_billing
        return calculate_move_out_billing(
            monthly_rent=Decimal(str(monthly_rent)),
            move_out_date=move_out_date,
        )

    def test_p07_last_day_not_prorated(self):
        """P-07: 月末退去 → 日割りなし（満月分）"""
        amount, is_prorated, days = self._calc(60000, date(2025, 1, 31))
        assert amount == Decimal("60000")
        assert is_prorated is False

    def test_p08_mid_month_prorated(self):
        """P-08: 月途中（15日）退去 → 15日分"""
        amount, is_prorated, days = self._calc(60000, date(2025, 1, 15))
        assert is_prorated is True
        assert days == 15
        # 60000 × 15/31 = 29,032.2... → 29,032
        assert amount == Decimal("29032")

    def test_first_day_move_out(self):
        """1日退去 → 1日分のみ"""
        amount, is_prorated, days = self._calc(60000, date(2025, 1, 1))
        assert is_prorated is True
        assert days == 1

    def test_february_last_day(self):
        """2月末日退去 → 日割りなし（平年28日）"""
        amount, is_prorated, days = self._calc(60000, date(2025, 2, 28))
        assert amount == Decimal("60000")
        assert is_prorated is False

    def test_february_leap_last_day(self):
        """うるう年2月29日退去 → 日割りなし"""
        amount, is_prorated, days = self._calc(60000, date(2024, 2, 29))
        assert amount == Decimal("60000")
        assert is_prorated is False


# =============================================================================
#  3. セキュリティユーティリティテスト
# =============================================================================


class TestSecurityUtils:
    """utils/security.py のユニットテスト"""

    def test_s01_hash_and_verify_success(self):
        """S-01: パスワードハッシュ化と正しいパスワードの検証が成功"""
        from src.backend.utils.security import hash_password, verify_password
        plain = "SecureP@ssw0rd!"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_s02_wrong_password_fails(self):
        """S-02: 誤ったパスワードで検証失敗"""
        from src.backend.utils.security import hash_password, verify_password
        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_s03_empty_string_fails(self):
        """S-03: 空文字列パスワードは異なるハッシュと一致しない"""
        from src.backend.utils.security import hash_password, verify_password
        hashed = hash_password("some_password")
        assert verify_password("", hashed) is False

    def test_hash_produces_different_values_each_time(self):
        """同じパスワードでも毎回異なるハッシュ（bcrypt のソルト）"""
        from src.backend.utils.security import hash_password
        plain = "same_password"
        h1 = hash_password(plain)
        h2 = hash_password(plain)
        assert h1 != h2  # salt が毎回異なる

    def test_s04_token_generation_length(self):
        """S-04: generate_token のデフォルト長は 64 文字（32バイト hex）"""
        from src.backend.utils.security import generate_token
        token = generate_token()
        assert len(token) == 64  # 32バイト → 64文字の hex

    def test_generate_token_custom_length(self):
        """generate_token のカスタム長が正しく機能する"""
        from src.backend.utils.security import generate_token
        token = generate_token(16)
        assert len(token) == 32  # 16バイト → 32文字の hex

    def test_tokens_are_unique(self):
        """生成されたトークンは毎回一意"""
        from src.backend.utils.security import generate_token
        tokens = {generate_token() for _ in range(100)}
        assert len(tokens) == 100

    def test_s05_safe_compare_equal(self):
        """S-05: safe_compare は同一文字列で True"""
        from src.backend.utils.security import safe_compare
        assert safe_compare("abc123", "abc123") is True

    def test_safe_compare_unequal(self):
        """safe_compare は異なる文字列で False"""
        from src.backend.utils.security import safe_compare
        assert safe_compare("abc123", "xyz789") is False

    def test_safe_compare_empty_strings(self):
        """safe_compare は空文字列同士で True"""
        from src.backend.utils.security import safe_compare
        assert safe_compare("", "") is True


# =============================================================================
#  4. ORM モデルテスト
# =============================================================================


class TestAdminUserModel:
    """AdminUser モデルのテスト"""

    def test_m07_is_locked_when_locked_until_future(self, db_session):
        """M-07: locked_until が未来の場合 is_locked=True"""
        from src.backend.models import AdminUser
        from src.backend.utils.security import hash_password
        user = AdminUser(
            id=99,
            username="test_locked",
            password_hash=hash_password("pass"),
            failed_login_count=5,
            locked_until=datetime.utcnow() + timedelta(minutes=30),
        )
        assert user.is_locked is True

    def test_m07_not_locked_when_locked_until_past(self, db_session):
        """M-07: locked_until が過去の場合 is_locked=False"""
        from src.backend.models import AdminUser
        from src.backend.utils.security import hash_password
        user = AdminUser(
            id=98,
            username="test_unlocked",
            password_hash=hash_password("pass"),
            failed_login_count=0,
            locked_until=datetime.utcnow() - timedelta(minutes=1),
        )
        assert user.is_locked is False

    def test_not_locked_when_locked_until_none(self, db_session):
        """locked_until=None の場合 is_locked=False"""
        from src.backend.models import AdminUser
        from src.backend.utils.security import hash_password
        user = AdminUser(
            id=97,
            username="test_none_lock",
            password_hash=hash_password("pass"),
            failed_login_count=0,
            locked_until=None,
        )
        assert user.is_locked is False


class TestPropertyModel:
    """Property モデルのテスト"""

    def test_m01_owned_property_creation(self, db_session):
        """M-01: 所有物件の必須フィールドが正常に保存される"""
        from src.backend.models import Property
        prop = Property(
            name="テスト物件",
            address="東京都渋谷区1-1-1",
            property_type="owned",
            purchase_price=Decimal("30000000"),
            purchase_date=date(2020, 1, 1),
            useful_life_years=22,
            land_price=Decimal("10000000"),
            is_active=True,
        )
        db_session.add(prop)
        db_session.commit()
        db_session.refresh(prop)
        assert prop.id is not None
        assert prop.property_type == "owned"

    def test_m02_leased_property_creation(self, db_session):
        """M-02: 賃貸転貸物件の必須フィールドが正常に保存される"""
        from src.backend.models import Property
        prop = Property(
            name="賃貸物件",
            address="東京都新宿区2-2-2",
            property_type="leased",
            monthly_rent_cost=Decimal("150000"),
            lease_start_date=date(2022, 1, 1),
            is_active=True,
        )
        db_session.add(prop)
        db_session.commit()
        db_session.refresh(prop)
        assert prop.id is not None
        assert prop.property_type == "leased"

    def test_m09_depreciable_cost_property(self, sample_owned_property):
        """M-09: depreciable_cost = 取得価格 - 土地価格"""
        prop = sample_owned_property
        expected = Decimal("50000000") - Decimal("20000000")
        assert prop.depreciable_cost == expected

    def test_depreciable_cost_none_when_no_purchase_price(self, db_session):
        """purchase_price がない場合 depreciable_cost は None"""
        from src.backend.models import Property
        prop = Property(
            name="賃貸テスト",
            address="東京",
            property_type="leased",
            monthly_rent_cost=Decimal("100000"),
            lease_start_date=date(2022, 1, 1),
            is_active=True,
        )
        assert prop.depreciable_cost is None

    def test_depreciable_cost_with_no_land_price(self, db_session):
        """土地価格なしの場合 depreciable_cost = purchase_price"""
        from src.backend.models import Property
        prop = Property(
            name="土地なし物件",
            address="東京",
            property_type="owned",
            purchase_price=Decimal("20000000"),
            purchase_date=date(2020, 1, 1),
            useful_life_years=22,
            is_active=True,
        )
        assert prop.depreciable_cost == Decimal("20000000")


class TestRoomModel:
    """Room モデルのテスト"""

    def test_m03_masked_key_number_normal(self, sample_room):
        """M-03: 通常長さの鍵番号がマスキングされる"""
        sample_room.key_number = "K-101"
        masked = sample_room.masked_key_number
        assert masked.startswith("K")
        assert masked.endswith("1")
        assert "*" in masked

    def test_masked_key_number_short(self, sample_room):
        """鍵番号が2文字以下は全てアスタリスク"""
        sample_room.key_number = "AB"
        assert sample_room.masked_key_number == "**"

    def test_masked_key_number_none(self, sample_room):
        """鍵番号なし → ダッシュ"""
        sample_room.key_number = None
        assert sample_room.masked_key_number == "—"

    def test_masked_key_number_single_char(self, sample_room):
        """鍵番号が1文字 → 1つのアスタリスク"""
        sample_room.key_number = "X"
        assert sample_room.masked_key_number == "*"


class TestTenantModel:
    """Tenant モデルのテスト"""

    def test_m11_current_lease_returns_active_lease(
        self, db_session, sample_tenant, sample_lease
    ):
        """M-11: current_lease が is_active=True の契約を返す"""
        db_session.refresh(sample_tenant)
        lease = sample_tenant.current_lease
        assert lease is not None
        assert lease.is_active is True

    def test_current_lease_returns_none_when_moved_out(
        self, db_session, sample_tenant, sample_lease
    ):
        """退去後は current_lease が None を返す"""
        sample_lease.is_active = False
        db_session.commit()
        db_session.refresh(sample_tenant)
        assert sample_tenant.current_lease is None


class TestLeaseModel:
    """Lease モデルのテスト"""

    def test_m04_lease_persisted(self, db_session, sample_lease):
        """M-04: 入居契約が正常に保存される"""
        assert sample_lease.id is not None
        assert sample_lease.is_active is True
        assert sample_lease.monthly_rent == Decimal("60000")


class TestRentBillingModel:
    """RentBilling モデルのテスト"""

    def test_m05_remaining_amount_unpaid(self, sample_rent_billing):
        """M-05: 未払い請求の残額は請求額全額"""
        assert sample_rent_billing.remaining_amount == Decimal("60000")

    def test_remaining_amount_partial(self, db_session, sample_rent_billing):
        """M-05: 一部入金後の残額"""
        sample_rent_billing.paid_amount = Decimal("30000")
        assert sample_rent_billing.remaining_amount == Decimal("30000")

    def test_remaining_amount_fully_paid(self, db_session, sample_rent_billing):
        """M-05: 全額入金後の残額は0"""
        sample_rent_billing.paid_amount = Decimal("60000")
        assert sample_rent_billing.remaining_amount == Decimal("0")

    def test_m06_is_overdue_true(self, db_session, sample_rent_billing):
        """M-06: 期限超過かつ未払い → is_overdue=True"""
        # due_date を過去に設定
        sample_rent_billing.due_date = date.today() - timedelta(days=1)
        sample_rent_billing.status = "unpaid"
        assert sample_rent_billing.is_overdue is True

    def test_m06_is_overdue_false_when_paid(self, db_session, sample_rent_billing):
        """M-06: 支払済みは期限超過でも is_overdue=False"""
        sample_rent_billing.due_date = date.today() - timedelta(days=5)
        sample_rent_billing.status = "paid"
        assert sample_rent_billing.is_overdue is False

    def test_m06_is_overdue_false_before_due_date(self, db_session, sample_rent_billing):
        """M-06: 未払いでも期限内は is_overdue=False"""
        sample_rent_billing.due_date = date.today() + timedelta(days=5)
        sample_rent_billing.status = "unpaid"
        assert sample_rent_billing.is_overdue is False

    def test_m12_billing_month_validation(self, db_session, sample_lease):
        """M-12: 無効な billing_month（0・13）は DB 制約違反"""
        from src.backend.models import RentBilling
        from sqlalchemy.exc import IntegrityError

        # month=13 は CheckConstraint 違反
        billing = RentBilling(
            lease_id=sample_lease.id,
            billing_year=2025,
            billing_month=13,
            billing_amount=60000,
            due_date=date(2025, 1, 27),
            status="unpaid",
            paid_amount=0,
        )
        db_session.add(billing)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_billing_year_validation_out_of_range(self, db_session, sample_lease):
        """M-12: 無効な billing_year（1999）は DB 制約違反"""
        from src.backend.models import RentBilling
        from sqlalchemy.exc import IntegrityError

        billing = RentBilling(
            lease_id=sample_lease.id,
            billing_year=1999,
            billing_month=1,
            billing_amount=60000,
            due_date=date(1999, 1, 27),
            status="unpaid",
            paid_amount=0,
        )
        db_session.add(billing)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()


class TestExpenseModel:
    """Expense モデルのテスト"""

    def test_m10_category_label_depreciation(self, db_session):
        """M-10: category_label が正しい表示名を返す"""
        from src.backend.models import Expense
        exp = Expense(
            expense_date=date(2025, 1, 1),
            category="depreciation",
            amount=1000000,
            fiscal_year=2025,
            is_active=True,
        )
        assert exp.category_label == "減価償却費"

    def test_category_label_repair(self, db_session):
        from src.backend.models import Expense
        exp = Expense(
            expense_date=date(2025, 1, 1),
            category="repair",
            amount=50000,
            fiscal_year=2025,
            is_active=True,
        )
        assert exp.category_label == "修繕費"

    def test_all_categories_have_labels(self):
        """全カテゴリコードがラベルを持つ"""
        from src.backend.models import Expense
        for code in Expense.CATEGORY_LABELS:
            exp = Expense(
                expense_date=date(2025, 1, 1),
                category=code,
                amount=1000,
                fiscal_year=2025,
                is_active=True,
            )
            assert exp.category_label != code  # コードそのものでないこと


class TestAuditLogModel:
    """AuditLog モデルのテスト"""

    def test_m08_get_changed_fields_empty(self, db_session):
        """M-08: changed_fields=None の場合は空リスト"""
        from src.backend.models import AuditLog
        log = AuditLog(
            action_type="view",
            entity_type="Tenant",
            entity_id=1,
        )
        assert log.get_changed_fields() == []

    def test_m08_get_changed_fields_json(self, db_session):
        """M-08: JSON 文字列から changed_fields リストを復元"""
        import json
        from src.backend.models import AuditLog
        fields = ["full_name", "phone"]
        log = AuditLog(
            action_type="update",
            entity_type="Tenant",
            entity_id=1,
            changed_fields=json.dumps(fields),
        )
        assert log.get_changed_fields() == fields

    def test_m08_get_old_values_json(self, db_session):
        """M-08: JSON 文字列から old_values dict を復元"""
        import json
        from src.backend.models import AuditLog
        old = {"full_name": "旧名前", "phone": "090-0000-0000"}
        log = AuditLog(
            action_type="update",
            entity_type="Tenant",
            entity_id=1,
            old_values=json.dumps(old, ensure_ascii=False),
        )
        assert log.get_old_values() == old

    def test_m08_get_new_values_empty(self, db_session):
        """M-08: new_values=None の場合は空 dict"""
        from src.backend.models import AuditLog
        log = AuditLog(
            action_type="create",
            entity_type="Tenant",
            entity_id=1,
        )
        assert log.get_new_values() == {}

    def test_get_changed_fields_invalid_json(self, db_session):
        """不正な JSON は空リストを返す（例外を raise しない）"""
        from src.backend.models import AuditLog
        log = AuditLog(
            action_type="view",
            entity_type="Tenant",
            entity_id=1,
            changed_fields="invalid json {{{",
        )
        assert log.get_changed_fields() == []


# =============================================================================
#  5. 統合計算テスト（ユーティリティの複合シナリオ）
# =============================================================================


class TestIntegratedCalculations:
    """
    複合シナリオのテスト:
    - 減価償却 + 日割り家賃の組み合わせ
    - 実際のビジネスシナリオに近い計算
    """

    def test_annual_depreciation_consistent_with_schedule(self):
        """
        期中取得物件の各年度償却費が
        年間償却費 × 月割り係数と一致することを確認。
        """
        from src.backend.utils.depreciation import (
            calculate_depreciation_schedule,
            get_depreciation_rate,
        )
        purchase_price = Decimal("30000000")
        land_price = Decimal("0")
        useful_life_years = 22
        purchase_date = date(2020, 7, 1)  # 7月取得

        rate = get_depreciation_rate(useful_life_years)
        full_year = (purchase_price * rate).quantize(Decimal("1"), rounding=ROUND_DOWN)
        # 初年度: 7〜12月 = 6ヶ月
        expected_first = (full_year * 6 / 12).quantize(Decimal("1"), rounding=ROUND_DOWN)

        schedules = calculate_depreciation_schedule(
            purchase_price=purchase_price,
            land_price=land_price,
            useful_life_years=useful_life_years,
            purchase_date=purchase_date,
        )
        assert schedules[0]["depreciation_amount"] == expected_first

    def test_prorated_rent_consistency(self):
        """
        入居月日割り計算の整合性チェック:
        入居日から月末の日数 + (月日数 - 入居日数) = 月日数 になること。
        """
        from src.backend.utils.prorate import (
            get_move_in_prorate_days,
            calculate_prorated_rent,
        )
        # 1月15日入居
        move_in = date(2025, 1, 15)
        days_in_month = 31
        target_days = get_move_in_prorate_days(move_in)

        assert target_days == 17  # 31 - 15 + 1

        rent = calculate_prorated_rent(
            monthly_rent=Decimal("62000"),
            days_in_month=days_in_month,
            target_days=target_days,
        )
        # 62000 × 17/31 = 34,000 (ちょうど割り切れる場合)
        # 実際: 62000 × 17/31 = 34,000.0 (62000/31 = 2000, 2000×17=34000)
        assert rent == Decimal("34000")

    def test_full_move_in_move_out_cycle_billing(self):
        """
        入退去サイクル全体の請求整合性:
        入居月日割り + 通常月 + 退去月日割り の合計が
        「月数 × 月額家賃」と概ね一致することを確認。
        """
        from src.backend.utils.prorate import (
            calculate_move_in_billing,
            calculate_move_out_billing,
        )
        monthly_rent = Decimal("60000")
        move_in = date(2025, 1, 15)
        move_out = date(2025, 3, 20)

        in_amount, _, _ = calculate_move_in_billing(monthly_rent, move_in)
        out_amount, _, _ = calculate_move_out_billing(monthly_rent, move_out)
        full_month = monthly_rent  # 2月は満月分

        total = in_amount + full_month + out_amount

        # 厳密な期待値計算
        # 入居月（1月）: 60000 × 17/31 = 32903
        # 2月: 60000
        # 退去月（3月）: 60000 × 20/31 = 38709
        expected = Decimal("32903") + Decimal("60000") + Decimal("38709")
        assert total == expected
