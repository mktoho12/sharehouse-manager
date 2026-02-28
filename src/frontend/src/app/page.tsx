"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import {
  dashboardApi,
  formatCurrency,
  ApiClientError,
} from "@/lib/api-client";
import type {
  DashboardResponse,
  MonthlyTrendItem,
  OverdueBillingItem,
} from "@/types/api";

// ============================================================
//  統計カードコンポーネント
// ============================================================
function StatCard({
  title,
  value,
  sub,
  color = "text-gray-900",
  icon,
  href,
}: {
  title: string;
  value: string;
  sub?: string;
  color?: string;
  icon: string;
  href?: string;
}) {
  const content = (
    <div className="stat-card h-full">
      <div className="flex items-start justify-between">
        <div className="min-w-0 flex-1">
          <p className="stat-label">{title}</p>
          <p className={`stat-value ${color}`}>{value}</p>
          {sub && <p className="stat-change text-gray-500 mt-1">{sub}</p>}
        </div>
        <span className="text-3xl opacity-80 flex-shrink-0 ml-2">{icon}</span>
      </div>
    </div>
  );

  if (href) {
    return (
      <Link
        href={href}
        className="block hover:shadow-md transition-shadow duration-150"
      >
        {content}
      </Link>
    );
  }
  return content;
}

// ============================================================
//  期限超過アラートテーブル
// ============================================================
function OverdueAlertTable({ items }: { items: OverdueBillingItem[] }) {
  if (items.length === 0) {
    return (
      <div className="text-center py-8">
        <p className="text-4xl mb-2">✅</p>
        <p className="text-sm text-gray-500">期限超過の未入金はありません</p>
      </div>
    );
  }

  return (
    <div className="table-container rounded-lg border border-gray-200">
      <table className="table">
        <thead>
          <tr>
            <th>住人名</th>
            <th>部屋番号</th>
            <th>物件名</th>
            <th>請求月</th>
            <th className="text-right">請求額</th>
            <th className="text-right">入金額</th>
            <th>滞納月数</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.billing_id} className="bg-red-50/30">
              <td className="font-medium">{item.tenant_name}</td>
              <td className="font-mono text-sm">{item.room_number}</td>
              <td className="text-gray-600 text-sm">{item.property_name}</td>
              <td className="text-sm">{item.billing_month}</td>
              <td className="text-right amount">
                {formatCurrency(item.billing_amount)}
              </td>
              <td className="text-right amount text-green-700">
                {formatCurrency(item.paid_amount)}
              </td>
              <td>
                <span className="badge-red">
                  {item.overdue_months}ヶ月
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ============================================================
//  収支グラフ
// ============================================================
function MonthlyTrendChart({ data }: { data: MonthlyTrendItem[] }) {
  const chartData = data.map((d) => ({
    name: `${d.year}/${String(d.month).padStart(2, "0")}`,
    収入: d.income,
    支出: d.expense,
    利益: d.profit,
  }));

  const formatYen = (value: number) =>
    new Intl.NumberFormat("ja-JP", {
      notation: "compact",
      style: "currency",
      currency: "JPY",
    }).format(value);

  return (
    <ResponsiveContainer width="100%" height={280}>
      <AreaChart
        data={chartData}
        margin={{ top: 4, right: 8, left: 0, bottom: 0 }}
      >
        <defs>
          <linearGradient id="colorIncome" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.15} />
            <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="colorExpense" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#ef4444" stopOpacity={0.15} />
            <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="colorProfit" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#22c55e" stopOpacity={0.2} />
            <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
          </linearGradient>
        </defs>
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
          formatter={(value: number) => [formatCurrency(value), ""]}
          labelStyle={{ fontWeight: "bold", marginBottom: 4 }}
          contentStyle={{
            borderRadius: "0.5rem",
            border: "1px solid #e5e7eb",
            boxShadow: "0 4px 6px -1px rgba(0,0,0,0.1)",
            fontSize: "0.75rem",
          }}
        />
        <Legend wrapperStyle={{ paddingTop: "1rem", fontSize: "0.75rem" }} />
        <Area
          type="monotone"
          dataKey="収入"
          stroke="#3b82f6"
          strokeWidth={2}
          fill="url(#colorIncome)"
        />
        <Area
          type="monotone"
          dataKey="支出"
          stroke="#ef4444"
          strokeWidth={2}
          fill="url(#colorExpense)"
        />
        <Area
          type="monotone"
          dataKey="利益"
          stroke="#22c55e"
          strokeWidth={2}
          fill="url(#colorProfit)"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

// ============================================================
//  ダッシュボードページ
// ============================================================
export default function DashboardPage() {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchDashboard = async () => {
      try {
        setLoading(true);
        setError(null);
        const dashboard = await dashboardApi.get();
        setData(dashboard);
      } catch (err) {
        if (err instanceof ApiClientError) {
          if (err.status === 401) {
            window.location.href = "/login";
            return;
          }
          setError(err.detail);
        } else {
          setError("ダッシュボードの読み込みに失敗しました");
        }
      } finally {
        setLoading(false);
      }
    };

    fetchDashboard();
  }, []);

  if (loading) {
    return (
      <div className="space-y-8">
        <div className="page-header">
          <div>
            <div className="h-8 bg-gray-200 rounded w-48 animate-pulse" />
            <div className="h-4 bg-gray-100 rounded w-32 mt-2 animate-pulse" />
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="stat-card animate-pulse">
              <div className="h-4 bg-gray-200 rounded w-2/3 mb-2" />
              <div className="h-8 bg-gray-100 rounded w-1/2" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="alert-error">
        <span>⚠️</span>
        <div>
          <p className="font-medium">読み込みエラー</p>
          <p className="text-sm mt-1">{error}</p>
          <button
            onClick={() => window.location.reload()}
            className="btn btn-sm mt-2 bg-red-100 text-red-800 hover:bg-red-200 border-0"
          >
            再読み込み
          </button>
        </div>
      </div>
    );
  }

  if (!data) return null;

  const { occupancy, rent_summary, overdue_billings, monthly_trends } = data;
  const currentYearMonth = `${rent_summary.year}年${rent_summary.month}月`;
  const paymentRate =
    rent_summary.total_billing > 0
      ? (rent_summary.total_paid / rent_summary.total_billing) * 100
      : null;

  return (
    <div className="space-y-8">
      {/* ページヘッダー */}
      <div className="page-header">
        <div>
          <h1 className="page-title">ダッシュボード</h1>
          <p className="page-subtitle">
            {currentYearMonth} 現在の状況
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/rent" className="btn btn-secondary btn-sm">
            💴 家賃管理
          </Link>
          <Link href="/finance" className="btn btn-primary btn-sm">
            📊 財務管理
          </Link>
        </div>
      </div>

      {/* 稼働状況サマリー */}
      <section>
        <h2 className="text-base font-semibold text-gray-700 mb-3">
          稼働状況
        </h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <StatCard
            title="総部屋数"
            value={`${occupancy.total_rooms}部屋`}
            icon="🏠"
            href="/properties"
          />
          <StatCard
            title="入居中"
            value={`${occupancy.occupied_rooms}部屋`}
            icon="👤"
            color="text-blue-600"
            href="/tenants"
          />
          <StatCard
            title="空室"
            value={`${occupancy.vacant_rooms}部屋`}
            icon="🔑"
            color={
              occupancy.vacant_rooms > 0 ? "text-red-600" : "text-green-600"
            }
          />
          <StatCard
            title="稼働率"
            value={`${occupancy.occupancy_rate.toFixed(1)}%`}
            sub={
              occupancy.total_beds !== undefined
                ? `ベッド: ${occupancy.occupied_beds ?? 0}/${occupancy.total_beds}`
                : undefined
            }
            icon="📈"
            color={
              occupancy.occupancy_rate >= 90
                ? "text-green-600"
                : occupancy.occupancy_rate >= 70
                  ? "text-yellow-600"
                  : "text-red-600"
            }
          />
        </div>
      </section>

      {/* 当月家賃サマリー */}
      <section>
        <h2 className="text-base font-semibold text-gray-700 mb-3">
          {currentYearMonth} 家賃状況
        </h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <StatCard
            title="請求合計"
            value={formatCurrency(rent_summary.total_billing)}
            sub={`全${rent_summary.total_count}件`}
            icon="📋"
            href="/rent"
          />
          <StatCard
            title="入金済"
            value={formatCurrency(rent_summary.total_paid)}
            sub={`${rent_summary.paid_count}件`}
            color="text-green-600"
            icon="✅"
          />
          <StatCard
            title="未入金"
            value={formatCurrency(rent_summary.total_unpaid)}
            sub={`${rent_summary.unpaid_count + rent_summary.partial_count}件`}
            color={rent_summary.total_unpaid > 0 ? "text-red-600" : "text-gray-900"}
            icon="⏳"
          />
          <StatCard
            title="入金率"
            value={paymentRate !== null ? `${paymentRate.toFixed(1)}%` : "—"}
            icon="💯"
            color={
              paymentRate !== null && paymentRate >= 90
                ? "text-green-600"
                : "text-yellow-600"
            }
          />
        </div>
      </section>

      {/* 収支トレンドグラフ */}
      <section className="card">
        <div className="card-header flex items-center justify-between">
          <h2 className="text-base font-semibold text-gray-900">
            直近の収支推移
          </h2>
          <Link href="/finance" className="text-sm text-blue-600 hover:underline">
            詳細を見る →
          </Link>
        </div>
        <div className="card-body">
          {monthly_trends.length > 0 ? (
            <MonthlyTrendChart data={monthly_trends} />
          ) : (
            <div className="text-center py-12 text-gray-400">
              <p className="text-3xl mb-2">📉</p>
              <p className="text-sm">収支データがありません</p>
              <p className="text-xs mt-1">
                家賃請求を生成して入金登録を行うと表示されます
              </p>
            </div>
          )}
        </div>
      </section>

      {/* 未入金アラート */}
      <section className="card">
        <div className="card-header flex items-center justify-between">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-gray-900">
              未入金アラート
            </h2>
            {overdue_billings.length > 0 && (
              <span className="badge-red">
                {overdue_billings.length}件
              </span>
            )}
          </div>
          <Link href="/rent" className="text-sm text-blue-600 hover:underline">
            家賃管理へ →
          </Link>
        </div>
        <div className="card-body">
          <OverdueAlertTable items={overdue_billings} />
        </div>
      </section>

      {/* クイックアクセス */}
      <section>
        <h2 className="text-base font-semibold text-gray-700 mb-3">
          クイックアクセス
        </h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { href: "/properties", icon: "🏢", label: "物件一覧" },
            { href: "/tenants", icon: "👥", label: "住人一覧" },
            { href: "/rent", icon: "💴", label: "当月家賃" },
            { href: "/finance", icon: "📊", label: "収支サマリー" },
            { href: "/tenants/new", icon: "➕", label: "住人登録" },
            { href: "/finance", icon: "📋", label: "経費登録" },
            { href: "/system/settings", icon: "⚙️", label: "システム設定" },
            { href: "/system/audit-log", icon: "🔍", label: "監査ログ" },
          ].map(({ href, icon, label }) => (
            <Link
              key={href}
              href={href}
              className="card p-4 flex flex-col items-center gap-2 hover:border-blue-300 hover:shadow-md transition-all duration-150 group"
            >
              <span className="text-3xl group-hover:scale-110 transition-transform">
                {icon}
              </span>
              <span className="text-sm font-medium text-gray-700 group-hover:text-blue-700">
                {label}
              </span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
