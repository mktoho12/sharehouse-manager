"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  rentApi,
  propertiesApi,
  formatCurrency,
  ApiClientError,
} from "@/lib/api-client";
import type {
  BillingDetailItem,
  RentBillingListResponse,
  PropertyListItem,
  RentPaymentCreate,
  PaymentMethod,
} from "@/types/api";
import { StatusBadge } from "@/components/DataTable";

// ============================================================
//  現在の年月を取得
// ============================================================
function getNow() {
  const now = new Date();
  return { year: now.getFullYear(), month: now.getMonth() + 1 };
}

// ============================================================
//  入金登録モーダル
// ============================================================
interface PaymentModalProps {
  billing: BillingDetailItem;
  onClose: () => void;
  onSuccess: () => void;
}

function PaymentModal({ billing, onClose, onSuccess }: PaymentModalProps) {
  const [form, setForm] = useState<RentPaymentCreate>({
    payment_date: new Date().toISOString().split("T")[0],
    amount: billing.remaining,
    payment_method: "transfer",
    transfer_name: "",
    memo: "",
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await rentApi.addPayment(billing.billing_id, {
        ...form,
        transfer_name: form.transfer_name || null,
        memo: form.memo || null,
      });
      onSuccess();
      onClose();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.detail);
      } else {
        setError("入金登録に失敗しました");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="payment-modal-title"
    >
      <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
        {/* ヘッダー */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
          <div>
            <h2 id="payment-modal-title" className="text-base font-semibold text-gray-900">
              入金登録
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              {billing.tenant_name} — {billing.room_number}（{billing.property_name}）
            </p>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 p-1 rounded"
            aria-label="閉じる"
          >
            ✕
          </button>
        </div>

        {/* 請求情報 */}
        <div className="px-6 pt-4 grid grid-cols-3 gap-3 text-sm">
          <div className="bg-gray-50 rounded p-3 text-center">
            <p className="text-xs text-gray-500">請求額</p>
            <p className="font-bold text-gray-900">{formatCurrency(billing.billing_amount)}</p>
          </div>
          <div className="bg-green-50 rounded p-3 text-center">
            <p className="text-xs text-gray-500">入金済</p>
            <p className="font-bold text-green-700">{formatCurrency(billing.paid_amount)}</p>
          </div>
          <div className="bg-red-50 rounded p-3 text-center">
            <p className="text-xs text-gray-500">残額</p>
            <p className="font-bold text-red-700">{formatCurrency(billing.remaining)}</p>
          </div>
        </div>

        {/* フォーム */}
        <form onSubmit={handleSubmit} className="px-6 py-4 space-y-4">
          {error && (
            <div className="alert-error text-sm">
              <span>⚠️</span>
              <p>{error}</p>
            </div>
          )}

          <div>
            <label className="form-label" htmlFor="payment_date">
              入金日 <span className="text-red-500">*</span>
            </label>
            <input
              id="payment_date"
              type="date"
              required
              value={form.payment_date}
              onChange={(e) =>
                setForm((f) => ({ ...f, payment_date: e.target.value }))
              }
              className="form-input"
            />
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
              value={form.amount}
              onChange={(e) =>
                setForm((f) => ({ ...f, amount: Number(e.target.value) }))
              }
              className="form-input"
            />
          </div>

          <div>
            <label className="form-label" htmlFor="payment_method">
              支払方法 <span className="text-red-500">*</span>
            </label>
            <select
              id="payment_method"
              value={form.payment_method}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  payment_method: e.target.value as PaymentMethod,
                }))
              }
              className="form-select"
            >
              <option value="transfer">振込</option>
              <option value="cash">現金</option>
              <option value="other">その他</option>
            </select>
          </div>

          {form.payment_method === "transfer" && (
            <div>
              <label className="form-label" htmlFor="transfer_name">
                振込名義
              </label>
              <input
                id="transfer_name"
                type="text"
                value={form.transfer_name ?? ""}
                onChange={(e) =>
                  setForm((f) => ({ ...f, transfer_name: e.target.value }))
                }
                placeholder="振込人の名前"
                className="form-input"
              />
            </div>
          )}

          <div>
            <label className="form-label" htmlFor="memo">
              メモ
            </label>
            <textarea
              id="memo"
              rows={2}
              value={form.memo ?? ""}
              onChange={(e) =>
                setForm((f) => ({ ...f, memo: e.target.value }))
              }
              className="form-textarea"
              placeholder="備考（任意）"
            />
          </div>

          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="btn btn-secondary flex-1"
            >
              キャンセル
            </button>
            <button
              type="submit"
              disabled={loading}
              className="btn btn-primary flex-1"
            >
              {loading ? "登録中..." : "入金登録"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ============================================================
//  請求行コンポーネント
// ============================================================
function BillingRow({
  billing,
  onPaymentClick,
  onCancelPayment,
}: {
  billing: BillingDetailItem;
  onPaymentClick: (billing: BillingDetailItem) => void;
  onCancelPayment: (paymentId: number) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const activePays = billing.payments.filter((p) => !p.is_cancelled);

  return (
    <>
      <tr
        className={`cursor-pointer transition-colors ${
          billing.is_overdue
            ? "bg-red-50/40 hover:bg-red-50"
            : "hover:bg-blue-50/30"
        }`}
        onClick={() => setExpanded((v) => !v)}
      >
        <td>
          <div className="font-medium text-gray-900">{billing.tenant_name}</div>
          <div className="text-xs text-gray-500">{billing.property_name}</div>
        </td>
        <td className="font-mono text-sm">{billing.room_number}</td>
        <td>
          <StatusBadge status={billing.status} />
          {billing.is_prorated && (
            <span className="ml-1 badge-orange text-xs">日割</span>
          )}
        </td>
        <td className="text-right amount">{formatCurrency(billing.billing_amount)}</td>
        <td className="text-right amount text-green-700">
          {formatCurrency(billing.paid_amount)}
        </td>
        <td className="text-right amount text-red-700">
          {billing.remaining > 0 ? formatCurrency(billing.remaining) : "—"}
        </td>
        <td>
          <div className="text-sm">{billing.due_date.replace(/-/g, "/")}</div>
          {billing.is_overdue && (
            <div className="text-xs text-red-600 font-medium">
              {billing.overdue_days}日超過
            </div>
          )}
        </td>
        <td>
          <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
            {billing.status !== "paid" && (
              <button
                onClick={() => onPaymentClick(billing)}
                className="btn btn-primary btn-sm"
              >
                入金登録
              </button>
            )}
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setExpanded((v) => !v)}
              aria-expanded={expanded}
            >
              {expanded ? "▲" : "▼"}
            </button>
          </div>
        </td>
      </tr>

      {/* 展開: 入金履歴 */}
      {expanded && activePays.length > 0 && (
        <tr>
          <td colSpan={8} className="bg-gray-50 px-6 py-3">
            <p className="text-xs font-semibold text-gray-500 mb-2 uppercase tracking-wide">
              入金履歴
            </p>
            <div className="space-y-2">
              {billing.payments.map((pay) => (
                <div
                  key={pay.id}
                  className={`flex items-center justify-between text-sm rounded px-3 py-2 ${
                    pay.is_cancelled
                      ? "bg-gray-100 text-gray-400 line-through"
                      : "bg-white border border-gray-200"
                  }`}
                >
                  <div className="flex items-center gap-4">
                    <span className="font-mono text-xs text-gray-500">
                      {pay.payment_date.replace(/-/g, "/")}
                    </span>
                    <span className="font-medium">
                      {formatCurrency(pay.amount)}
                    </span>
                    <span className="text-gray-500 text-xs">
                      {pay.payment_method === "transfer"
                        ? `振込${pay.transfer_name ? ` (${pay.transfer_name})` : ""}`
                        : pay.payment_method === "cash"
                        ? "現金"
                        : "その他"}
                    </span>
                    {pay.memo && (
                      <span className="text-gray-400 text-xs">{pay.memo}</span>
                    )}
                  </div>
                  {!pay.is_cancelled && (
                    <button
                      onClick={() => onCancelPayment(pay.id)}
                      className="text-xs text-red-600 hover:text-red-800 hover:underline ml-4"
                    >
                      取消
                    </button>
                  )}
                </div>
              ))}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

// ============================================================
//  家賃管理ページ
// ============================================================
export default function RentPage() {
  const now = getNow();
  const [year, setYear] = useState(now.year);
  const [month, setMonth] = useState(now.month);
  const [data, setData] = useState<RentBillingListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [properties, setProperties] = useState<PropertyListItem[]>([]);
  const [propertyFilter, setPropertyFilter] = useState<number | undefined>();
  const [selectedBilling, setSelectedBilling] = useState<BillingDetailItem | null>(null);
  const [generating, setGenerating] = useState(false);

  // 物件一覧取得
  useEffect(() => {
    propertiesApi
      .list({ active: true })
      .then((d) => setProperties(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  // 家賃請求一覧取得
  const fetchBillings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await rentApi.billings({
        year,
        month,
        status: statusFilter !== "all" ? statusFilter : undefined,
        property_id: propertyFilter,
      });
      setData(res);
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 401) {
          window.location.href = "/login";
          return;
        }
        setError(err.detail);
      } else {
        setError("家賃請求データの取得に失敗しました");
      }
    } finally {
      setLoading(false);
    }
  }, [year, month, statusFilter, propertyFilter]);

  useEffect(() => {
    fetchBillings();
  }, [fetchBillings]);

  // 月次家賃請求生成
  const handleGenerate = async () => {
    if (
      !confirm(
        `${year}年${month}月の家賃請求を生成しますか？\n既に存在する請求はスキップされます。`
      )
    )
      return;
    setGenerating(true);
    try {
      const res = await rentApi.generate({ year, month });
      alert(res.message);
      fetchBillings();
    } catch (err) {
      if (err instanceof ApiClientError) {
        alert(`エラー: ${err.detail}`);
      } else {
        alert("請求生成に失敗しました");
      }
    } finally {
      setGenerating(false);
    }
  };

  // 入金取消
  const handleCancelPayment = async (paymentId: number) => {
    if (!confirm("この入金を取り消しますか？")) return;
    try {
      await rentApi.cancelPayment(paymentId);
      fetchBillings();
    } catch (err) {
      if (err instanceof ApiClientError) {
        alert(`エラー: ${err.detail}`);
      }
    }
  };

  // 前月・翌月ナビゲーション
  const prevMonth = () => {
    if (month === 1) {
      setYear((y) => y - 1);
      setMonth(12);
    } else {
      setMonth((m) => m - 1);
    }
  };
  const nextMonth = () => {
    if (month === 12) {
      setYear((y) => y + 1);
      setMonth(1);
    } else {
      setMonth((m) => m + 1);
    }
  };

  const { billings = [], summary } = data ?? { billings: [] };

  return (
    <div className="space-y-6">
      {/* ページヘッダー */}
      <div className="page-header">
        <div>
          <h1 className="page-title">家賃管理</h1>
          <p className="page-subtitle">
            {year}年{month}月の入金状況
          </p>
        </div>
        <button
          onClick={handleGenerate}
          disabled={generating}
          className="btn btn-primary"
        >
          {generating ? "生成中..." : `📋 ${year}年${month}月の請求を生成`}
        </button>
      </div>

      {/* 月ナビゲーション */}
      <div className="flex items-center gap-3">
        <button onClick={prevMonth} className="btn btn-secondary btn-sm">
          ‹ 前月
        </button>
        <div className="flex items-center gap-2">
          <select
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="form-select text-sm py-1.5 w-24"
          >
            {Array.from({ length: 5 }, (_, i) => now.year - 2 + i).map((y) => (
              <option key={y} value={y}>
                {y}年
              </option>
            ))}
          </select>
          <select
            value={month}
            onChange={(e) => setMonth(Number(e.target.value))}
            className="form-select text-sm py-1.5 w-20"
          >
            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
              <option key={m} value={m}>
                {m}月
              </option>
            ))}
          </select>
        </div>
        <button onClick={nextMonth} className="btn btn-secondary btn-sm">
          翌月 ›
        </button>
        <button
          onClick={() => {
            setYear(now.year);
            setMonth(now.month);
          }}
          className="btn btn-secondary btn-sm ml-2"
        >
          今月
        </button>
      </div>

      {/* サマリーカード */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="stat-card">
            <p className="stat-label">請求合計</p>
            <p className="stat-value">{formatCurrency(summary.total_billing)}</p>
          </div>
          <div className="stat-card">
            <p className="stat-label">入金済</p>
            <p className="stat-value text-green-600">
              {formatCurrency(summary.total_paid)}
            </p>
            <p className="stat-change text-green-600">{summary.paid_count}件</p>
          </div>
          <div className="stat-card">
            <p className="stat-label">未入金</p>
            <p className="stat-value text-red-600">
              {formatCurrency(summary.total_billing - summary.total_paid)}
            </p>
            <p className="stat-change text-red-600">{summary.unpaid_count}件</p>
          </div>
          <div className="stat-card">
            <p className="stat-label">入金率</p>
            <p
              className={`stat-value ${
                summary.total_billing > 0 &&
                summary.total_paid / summary.total_billing >= 0.9
                  ? "text-green-600"
                  : "text-yellow-600"
              }`}
            >
              {summary.total_billing > 0
                ? `${((summary.total_paid / summary.total_billing) * 100).toFixed(1)}%`
                : "—"}
            </p>
          </div>
        </div>
      )}

      {/* フィルター */}
      <div className="flex flex-wrap items-center gap-3">
        {/* ステータスフィルター */}
        <div className="flex rounded-md border border-gray-300 overflow-hidden text-sm">
          {[
            { value: "all", label: "すべて" },
            { value: "unpaid", label: "未入金" },
            { value: "partial", label: "一部入金" },
            { value: "paid", label: "入金済" },
          ].map(({ value, label }) => (
            <button
              key={value}
              onClick={() => setStatusFilter(value)}
              className={[
                "px-4 py-2 font-medium transition-colors",
                statusFilter === value
                  ? "bg-blue-600 text-white"
                  : "bg-white text-gray-700 hover:bg-gray-50",
              ].join(" ")}
            >
              {label}
            </button>
          ))}
        </div>

        {/* 物件フィルター */}
        <select
          value={propertyFilter ?? ""}
          onChange={(e) =>
            setPropertyFilter(e.target.value ? Number(e.target.value) : undefined)
          }
          className="form-select text-sm py-1.5 max-w-[180px]"
        >
          <option value="">すべての物件</option>
          {properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      {/* エラー */}
      {error && (
        <div className="alert-error">
          <span>⚠️</span>
          <p>{error}</p>
        </div>
      )}

      {/* テーブル */}
      <div className="card overflow-hidden">
        <div className="table-container">
          <table className="table">
            <thead>
              <tr>
                <th>住人名 / 物件</th>
                <th>部屋番号</th>
                <th>状態</th>
                <th className="text-right">請求額</th>
                <th className="text-right">入金額</th>
                <th className="text-right">残額</th>
                <th>期限</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody className="bg-white">
              {loading ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    {Array.from({ length: 8 }).map((_, j) => (
                      <td key={j} className="px-4 py-3">
                        <div className="h-4 bg-gray-200 rounded w-3/4"></div>
                      </td>
                    ))}
                  </tr>
                ))
              ) : billings.length === 0 ? (
                <tr>
                  <td colSpan={8} className="text-center py-16">
                    <div className="empty-state">
                      <div className="empty-state-icon">💴</div>
                      <h3 className="empty-state-title">
                        請求データがありません
                      </h3>
                      <p className="empty-state-description mb-4">
                        「{year}年{month}月の請求を生成」ボタンで請求を作成してください
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                billings.map((billing) => (
                  <BillingRow
                    key={billing.billing_id}
                    billing={billing}
                    onPaymentClick={(b) => setSelectedBilling(b)}
                    onCancelPayment={handleCancelPayment}
                  />
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 注記 */}
      <p className="text-xs text-gray-400 text-center">
        ⚠ 入金取消操作は監査ログに記録されます
      </p>

      {/* 入金登録モーダル */}
      {selectedBilling && (
        <PaymentModal
          billing={selectedBilling}
          onClose={() => setSelectedBilling(null)}
          onSuccess={fetchBillings}
        />
      )}
    </div>
  );
}
