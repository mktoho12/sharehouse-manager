"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import {
  financeApi,
  propertiesApi,
  formatCurrency,
  ApiClientError,
} from "@/lib/api-client";
import type {
  FinanceSummaryResponse,
  ExpenseResponse,
  PropertyListItem,
  ExpenseCreate,
  ExpenseCategory,
  PropertyListItem as PropItem,
} from "@/types/api";
import { EXPENSE_CATEGORY_LABELS } from "@/types/api";

// ============================================================
//  現在年を取得
// ============================================================
const CURRENT_YEAR = new Date().getFullYear();

// ============================================================
//  費用カテゴリ選択肢
// ============================================================
const EXPENSE_CATEGORIES: ExpenseCategory[] = [
  "repair",
  "management_fee",
  "insurance",
  "property_tax",
  "utilities",
  "advertising",
  "loan_interest",
  "lease_cost",
  "misc",
];

// ============================================================
//  収支グラフ
// ============================================================
function FinanceBarChart({ data }: { data: FinanceSummaryResponse }) {
  const chartData = data.monthly_summary.map((m) => ({
    name: `${m.month}月`,
    家賃収入: m.rent_income,
    経費: m.expense_total,
    利益: m.profit,
  }));

  const formatYen = (value: number) =>
    new Intl.NumberFormat("ja-JP", {
      notation: "compact",
      style: "currency",
      currency: "JPY",
    }).format(value);

  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis
          dataKey="name"
          tick={{ fontSize: 11, fill: "#6b7280" }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          tickFormatter={formatYen}
          tick={{ fontSize: 11, fill: "#6b7280" }}
          axisLine={false}
          tickLine={false}
          width={72}
        />
        <Tooltip
          formatter={(value: number) => formatCurrency(value)}
          labelStyle={{ fontWeight: "bold" }}
          contentStyle={{
            borderRadius: "0.5rem",
            border: "1px solid #e5e7eb",
            boxShadow: "0 4px 6px -1px rgba(0,0,0,0.1)",
          }}
        />
        <Legend wrapperStyle={{ paddingTop: "1rem", fontSize: "0.75rem" }} />
        <Bar dataKey="家賃収入" fill="#3b82f6" radius={[3, 3, 0, 0]} />
        <Bar dataKey="経費" fill="#ef4444" radius={[3, 3, 0, 0]} />
        <Bar dataKey="利益" fill="#22c55e" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

// ============================================================
//  経費登録フォーム（インライン）
// ============================================================
interface ExpenseFormProps {
  properties: PropItem[];
  fiscalYear: number;
  onSuccess: () => void;
  onCancel: () => void;
}

function ExpenseForm({ properties, fiscalYear, onSuccess, onCancel }: ExpenseFormProps) {
  const today = new Date().toISOString().split("T")[0];
  const [form, setForm] = useState<ExpenseCreate>({
    property_id: undefined,
    expense_date: today,
    category: "repair",
    amount: 0,
    description: "",
    fiscal_year: fiscalYear,
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await financeApi.createExpense({
        ...form,
        property_id: form.property_id || null,
        description: form.description || null,
        fiscal_year: form.fiscal_year ?? fiscalYear,
      });
      onSuccess();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.detail);
      } else {
        setError("経費登録に失敗しました");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card p-5 border-blue-200 bg-blue-50/30">
      <h3 className="text-sm font-semibold text-gray-900 mb-4">経費を登録</h3>
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="alert-error text-sm">
            <span>⚠️</span>
            <p>{error}</p>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="form-label" htmlFor="expense_date">
              支出日 <span className="text-red-500">*</span>
            </label>
            <input
              id="expense_date"
              type="date"
              required
              value={form.expense_date}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  expense_date: e.target.value,
                  fiscal_year: new Date(e.target.value).getFullYear(),
                }))
              }
              className="form-input"
            />
          </div>

          <div>
            <label className="form-label" htmlFor="category">
              費目 <span className="text-red-500">*</span>
            </label>
            <select
              id="category"
              value={form.category}
              onChange={(e) =>
                setForm((f) => ({ ...f, category: e.target.value as ExpenseCategory }))
              }
              className="form-select"
            >
              {EXPENSE_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {EXPENSE_CATEGORY_LABELS[cat]}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="form-label" htmlFor="amount">
              金額（円） <span className="text-red-500">*</span>
            </label>
            <input
              id="amount"
              type="number"
              required
              min={1}
              step={1}
              value={form.amount || ""}
              onChange={(e) =>
                setForm((f) => ({ ...f, amount: Number(e.target.value) }))
              }
              className="form-input"
            />
          </div>

          <div>
            <label className="form-label" htmlFor="property_id">
              物件（任意 / 共通経費は空欄）
            </label>
            <select
              id="property_id"
              value={form.property_id ?? ""}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  property_id: e.target.value ? Number(e.target.value) : undefined,
                }))
              }
              className="form-select"
            >
              <option value="">共通経費（物件なし）</option>
              {properties.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="form-label" htmlFor="description">
            摘要
          </label>
          <textarea
            id="description"
            rows={2}
            value={form.description ?? ""}
            onChange={(e) =>
              setForm((f) => ({ ...f, description: e.target.value }))
            }
            className="form-textarea"
            placeholder="内容の説明（任意）"
          />
        </div>

        <div className="flex gap-3">
          <button type="button" onClick={onCancel} className="btn btn-secondary">
            キャンセル
          </button>
          <button type="submit" disabled={loading} className="btn btn-primary">
            {loading ? "登録中..." : "経費を登録"}
          </button>
        </div>
      </form>
    </div>
  );
}

// ============================================================
//  財務管理ページ
// ============================================================
export default function FinancePage() {
  const [year, setYear] = useState(CURRENT_YEAR);
  const [summary, setSummary] = useState<FinanceSummaryResponse | null>(null);
  const [expenses, setExpenses] = useState<ExpenseResponse[]>([]);
  const [properties, setProperties] = useState<PropertyListItem[]>([]);
  const [propertyFilter, setPropertyFilter] = useState<number | undefined>();
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [loadingExpenses, setLoadingExpenses] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showExpenseForm, setShowExpenseForm] = useState(false);
  const [activeTab, setActiveTab] = useState<"summary" | "expenses" | "depreciation">(
    "summary"
  );
  const [autoBookingYear, setAutoBookingYear] = useState(CURRENT_YEAR);
  const [autoBooking, setAutoBooking] = useState(false);

  // 物件一覧取得
  useEffect(() => {
    propertiesApi
      .list({ active: true })
      .then((d) => setProperties(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  // 収支サマリー取得
  const fetchSummary = useCallback(async () => {
    setLoadingSummary(true);
    try {
      const res = await financeApi.summary({
        year,
        property_id: propertyFilter,
      });
      setSummary(res);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        window.location.href = "/login";
        return;
      }
      setError("財務データの取得に失敗しました");
    } finally {
      setLoadingSummary(false);
    }
  }, [year, propertyFilter]);

  // 経費一覧取得
  const fetchExpenses = useCallback(async () => {
    setLoadingExpenses(true);
    try {
      const res = await financeApi.expenses({
        year,
        property_id: propertyFilter,
        category: categoryFilter || undefined,
      });
      setExpenses(Array.isArray(res) ? res : []);
    } catch {
      // エラーは無視（サマリーが主）
    } finally {
      setLoadingExpenses(false);
    }
  }, [year, propertyFilter, categoryFilter]);

  useEffect(() => {
    fetchSummary();
    fetchExpenses();
  }, [fetchSummary, fetchExpenses]);

  // 経費削除
  const handleDeleteExpense = async (expense: ExpenseResponse) => {
    if (expense.is_depreciation) {
      alert("減価償却費は自動計上のため削除できません");
      return;
    }
    if (!confirm(`経費「${expense.category_label}: ${formatCurrency(expense.amount)}」を削除しますか？`))
      return;
    try {
      await financeApi.deleteExpense(expense.id);
      fetchExpenses();
      fetchSummary();
    } catch (err) {
      if (err instanceof ApiClientError) {
        alert(`エラー: ${err.detail}`);
      }
    }
  };

  // 減価償却自動計上
  const handleAutoBook = async () => {
    if (
      !confirm(
        `${autoBookingYear}年度の減価償却費を自動計上しますか？\n既に計上済みの場合はスキップされます。`
      )
    )
      return;
    setAutoBooking(true);
    try {
      const res = await financeApi.autoBookDepreciation({ fiscal_year: autoBookingYear });
      alert(res.message);
      fetchExpenses();
      fetchSummary();
    } catch (err) {
      if (err instanceof ApiClientError) {
        alert(`エラー: ${err.detail}`);
      }
    } finally {
      setAutoBooking(false);
    }
  };

  // CSV出力
  const handleCsvExport = () => {
    window.open(`/api/v1/finance/export/csv?year=${year}`, "_blank");
  };

  return (
    <div className="space-y-6">
      {/* ページヘッダー */}
      <div className="page-header">
        <div>
          <h1 className="page-title">財務管理</h1>
          <p className="page-subtitle">{year}年度の収支・経費管理</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <button onClick={handleCsvExport} className="btn btn-secondary">
            📥 確定申告CSV
          </button>
          <button
            onClick={() => setShowExpenseForm(true)}
            className="btn btn-primary"
          >
            ＋ 経費を登録
          </button>
        </div>
      </div>

      {/* フィルター */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={year}
          onChange={(e) => setYear(Number(e.target.value))}
          className="form-select text-sm py-1.5 w-24"
        >
          {Array.from({ length: 5 }, (_, i) => CURRENT_YEAR - 2 + i).map((y) => (
            <option key={y} value={y}>
              {y}年度
            </option>
          ))}
        </select>

        <select
          value={propertyFilter ?? ""}
          onChange={(e) =>
            setPropertyFilter(e.target.value ? Number(e.target.value) : undefined)
          }
          className="form-select text-sm py-1.5 max-w-[180px]"
        >
          <option value="">全物件合計</option>
          {properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      {/* 経費登録フォーム */}
      {showExpenseForm && (
        <ExpenseForm
          properties={properties}
          fiscalYear={year}
          onSuccess={() => {
            setShowExpenseForm(false);
            fetchExpenses();
            fetchSummary();
          }}
          onCancel={() => setShowExpenseForm(false)}
        />
      )}

      {/* エラー */}
      {error && (
        <div className="alert-error">
          <span>⚠️</span>
          <p>{error}</p>
        </div>
      )}

      {/* 年間サマリーカード */}
      {summary && !loadingSummary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="stat-card">
            <p className="stat-label">家賃収入合計</p>
            <p className="stat-value text-blue-600">
              {formatCurrency(summary.annual_summary.total_rent_income)}
            </p>
          </div>
          <div className="stat-card">
            <p className="stat-label">経費合計</p>
            <p className="stat-value text-red-600">
              {formatCurrency(summary.annual_summary.total_expense)}
            </p>
          </div>
          <div className="stat-card">
            <p className="stat-label">減価償却費</p>
            <p className="stat-value text-orange-600">
              {formatCurrency(summary.annual_summary.total_depreciation)}
            </p>
          </div>
          <div className="stat-card">
            <p className="stat-label">不動産所得（申告用）</p>
            <p
              className={`stat-value ${
                summary.annual_summary.real_estate_income >= 0
                  ? "text-green-600"
                  : "text-red-600"
              }`}
            >
              {formatCurrency(summary.annual_summary.real_estate_income)}
            </p>
          </div>
        </div>
      )}

      {/* タブ */}
      <div className="border-b border-gray-200">
        <nav className="-mb-px flex gap-6">
          {[
            { id: "summary", label: "収支グラフ" },
            { id: "expenses", label: "経費一覧" },
            { id: "depreciation", label: "減価償却" },
          ].map(({ id, label }) => (
            <button
              key={id}
              onClick={() => setActiveTab(id as typeof activeTab)}
              className={[
                "pb-3 text-sm font-medium border-b-2 transition-colors",
                activeTab === id
                  ? "border-blue-600 text-blue-600"
                  : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300",
              ].join(" ")}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* タブコンテンツ: 収支グラフ */}
      {activeTab === "summary" && (
        <div className="space-y-6">
          {/* 月次収支グラフ */}
          <div className="card">
            <div className="card-header">
              <h2 className="text-base font-semibold text-gray-900">
                {year}年度 月次収支
              </h2>
            </div>
            <div className="card-body">
              {loadingSummary ? (
                <div className="flex items-center justify-center h-64">
                  <div className="spinner w-8 h-8"></div>
                </div>
              ) : summary && summary.monthly_summary.length > 0 ? (
                <FinanceBarChart data={summary} />
              ) : (
                <div className="text-center py-12 text-gray-400">
                  <p className="text-3xl mb-2">📊</p>
                  <p className="text-sm">データがありません</p>
                </div>
              )}
            </div>
          </div>

          {/* カテゴリ別経費内訳 */}
          {summary && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* カテゴリ別 */}
              <div className="card">
                <div className="card-header">
                  <h2 className="text-sm font-semibold text-gray-900">
                    費目別経費内訳
                  </h2>
                </div>
                <div className="card-body p-0">
                  <table className="table">
                    <tbody>
                      {(
                        Object.entries(summary.expense_by_category) as [
                          string,
                          number
                        ][]
                      )
                        .filter(([, amount]) => amount > 0)
                        .sort(([, a], [, b]) => b - a)
                        .map(([cat, amount]) => (
                          <tr key={cat}>
                            <td className="text-gray-700">
                              {EXPENSE_CATEGORY_LABELS[cat as ExpenseCategory] ?? cat}
                            </td>
                            <td className="text-right amount font-medium">
                              {formatCurrency(amount)}
                            </td>
                            <td className="w-32">
                              <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
                                <div
                                  className="h-full bg-blue-500 rounded-full"
                                  style={{
                                    width: `${
                                      summary.annual_summary.total_expense > 0
                                        ? (amount / summary.annual_summary.total_expense) * 100
                                        : 0
                                    }%`,
                                  }}
                                />
                              </div>
                            </td>
                          </tr>
                        ))}
                      {Object.values(summary.expense_by_category).every(
                        (v) => v === 0
                      ) && (
                        <tr>
                          <td colSpan={3} className="text-center py-8 text-gray-400">
                            経費データがありません
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* 物件別内訳 */}
              <div className="card">
                <div className="card-header">
                  <h2 className="text-sm font-semibold text-gray-900">
                    物件別収支
                  </h2>
                </div>
                <div className="card-body p-0">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>物件名</th>
                        <th className="text-right">収入</th>
                        <th className="text-right">経費</th>
                        <th className="text-right">利益</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.property_breakdown.map((pb) => (
                        <tr key={pb.property_id}>
                          <td className="text-sm">{pb.property_name}</td>
                          <td className="text-right amount text-blue-600">
                            {formatCurrency(pb.rent_income)}
                          </td>
                          <td className="text-right amount text-red-600">
                            {formatCurrency(pb.expense)}
                          </td>
                          <td
                            className={`text-right amount font-medium ${
                              pb.profit >= 0 ? "text-green-600" : "text-red-600"
                            }`}
                          >
                            {formatCurrency(pb.profit)}
                          </td>
                        </tr>
                      ))}
                      {summary.property_breakdown.length === 0 && (
                        <tr>
                          <td colSpan={4} className="text-center py-8 text-gray-400">
                            データがありません
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* タブコンテンツ: 経費一覧 */}
      {activeTab === "expenses" && (
        <div className="space-y-4">
          {/* 経費フィルター */}
          <div className="flex flex-wrap gap-3 items-center">
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="form-select text-sm py-1.5 max-w-[200px]"
            >
              <option value="">すべての費目</option>
              {EXPENSE_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {EXPENSE_CATEGORY_LABELS[cat]}
                </option>
              ))}
            </select>
          </div>

          {/* 経費テーブル */}
          <div className="card overflow-hidden">
            <div className="table-container">
              <table className="table">
                <thead>
                  <tr>
                    <th>支出日</th>
                    <th>物件</th>
                    <th>費目</th>
                    <th className="text-right">金額</th>
                    <th>摘要</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody className="bg-white">
                  {loadingExpenses ? (
                    Array.from({ length: 6 }).map((_, i) => (
                      <tr key={i} className="animate-pulse">
                        {Array.from({ length: 6 }).map((_, j) => (
                          <td key={j} className="px-4 py-3">
                            <div className="h-4 bg-gray-200 rounded w-3/4"></div>
                          </td>
                        ))}
                      </tr>
                    ))
                  ) : expenses.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="text-center py-16">
                        <div className="empty-state">
                          <div className="empty-state-icon">🧾</div>
                          <h3 className="empty-state-title">経費がありません</h3>
                          <p className="empty-state-description">
                            経費を登録して確定申告に備えましょう
                          </p>
                        </div>
                      </td>
                    </tr>
                  ) : (
                    expenses.map((expense) => (
                      <tr
                        key={expense.id}
                        className={expense.is_depreciation ? "bg-orange-50/30" : ""}
                      >
                        <td className="text-sm font-mono">
                          {expense.expense_date.replace(/-/g, "/")}
                        </td>
                        <td className="text-sm text-gray-600">
                          {properties.find((p) => p.id === expense.property_id)
                            ?.name ?? "共通"}
                        </td>
                        <td>
                          <span
                            className={
                              expense.is_depreciation ? "badge-orange" : "badge-blue"
                            }
                          >
                            {expense.category_label}
                          </span>
                        </td>
                        <td className="text-right amount font-medium">
                          {formatCurrency(expense.amount)}
                        </td>
                        <td className="text-sm text-gray-500 max-w-xs truncate">
                          {expense.description || "—"}
                        </td>
                        <td>
                          {!expense.is_depreciation && (
                            <button
                              onClick={() => handleDeleteExpense(expense)}
                              className="text-xs text-red-600 hover:text-red-800 hover:underline"
                            >
                              削除
                            </button>
                          )}
                          {expense.is_depreciation && (
                            <span className="text-xs text-gray-400">自動計上</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* 合計 */}
          {!loadingExpenses && expenses.length > 0 && (
            <div className="text-right text-sm font-medium text-gray-700 pr-2">
              合計:{" "}
              <span className="text-red-600 font-bold">
                {formatCurrency(expenses.reduce((s, e) => s + e.amount, 0))}
              </span>
            </div>
          )}
        </div>
      )}

      {/* タブコンテンツ: 減価償却 */}
      {activeTab === "depreciation" && (
        <div className="space-y-6">
          {/* 自動計上ツール */}
          <div className="card p-5 border-orange-200 bg-orange-50/30">
            <h3 className="text-sm font-semibold text-gray-900 mb-3">
              減価償却費 自動計上
            </h3>
            <p className="text-xs text-gray-500 mb-4">
              購入物件の法定耐用年数に基づく定額法の減価償却費を、自動的に経費に計上します。
              既に計上済みの年度はスキップされます。
            </p>
            <div className="flex items-center gap-3">
              <select
                value={autoBookingYear}
                onChange={(e) => setAutoBookingYear(Number(e.target.value))}
                className="form-select text-sm py-1.5 w-24"
              >
                {Array.from({ length: 5 }, (_, i) => CURRENT_YEAR - 2 + i).map(
                  (y) => (
                    <option key={y} value={y}>
                      {y}年度
                    </option>
                  )
                )}
              </select>
              <button
                onClick={handleAutoBook}
                disabled={autoBooking}
                className="btn btn-primary"
              >
                {autoBooking ? "計上中..." : "減価償却費を計上"}
              </button>
            </div>
          </div>

          {/* 減価償却スケジュールリンク */}
          <div className="card p-5">
            <h3 className="text-sm font-semibold text-gray-900 mb-3">
              減価償却スケジュール
            </h3>
            <p className="text-xs text-gray-500 mb-4">
              物件ごとの減価償却スケジュール（帳簿価額の推移）を確認できます。
            </p>
            {properties
              .filter(() => true) // owned物件のみ理想だが、APIが区別するため全件表示
              .map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0"
                >
                  <span className="text-sm font-medium">{p.name}</span>
                  <Link
                    href={`/finance/depreciation?property_id=${p.id}`}
                    className="btn btn-secondary btn-sm"
                  >
                    スケジュール確認 →
                  </Link>
                </div>
              ))}
            {properties.length === 0 && (
              <p className="text-sm text-gray-400">物件が登録されていません</p>
            )}
          </div>
        </div>
      )}

      {/* 注記 */}
      <p className="text-xs text-gray-400 text-center">
        ⚠ 本データは確定申告の参考値です。申告前に税理士にご確認ください
      </p>
    </div>
  );
}
