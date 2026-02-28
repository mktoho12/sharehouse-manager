"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { propertiesApi, formatCurrency, ApiClientError } from "@/lib/api-client";
import type { PropertyListItem } from "@/types/api";
import { StatusBadge } from "@/components/DataTable";

// ============================================================
//  物件カードコンポーネント
// ============================================================
function PropertyCard({ property }: { property: PropertyListItem }) {
  const occupancyColor =
    property.occupancy_rate >= 90
      ? "text-green-600"
      : property.occupancy_rate >= 70
        ? "text-yellow-600"
        : "text-red-600";

  return (
    <Link
      href={`/properties/${property.id}`}
      className="card block p-5 hover:border-blue-300 hover:shadow-md transition-all duration-150 group"
    >
      <div className="flex items-start justify-between mb-3">
        <div className="flex-1 min-w-0">
          <h3 className="text-base font-semibold text-gray-900 group-hover:text-blue-700 truncate">
            {property.name}
          </h3>
          <p className="text-xs text-gray-500 mt-0.5 truncate">
            📍 {property.address}
          </p>
        </div>
        <div className="ml-2 flex-shrink-0">
          <StatusBadge status={property.property_type} />
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3 text-center">
        <div className="bg-gray-50 rounded-md p-2">
          <div className="text-lg font-bold text-gray-900">
            {property.total_rooms}
          </div>
          <div className="text-xs text-gray-500">総部屋数</div>
        </div>
        <div className="bg-gray-50 rounded-md p-2">
          <div className={`text-lg font-bold ${occupancyColor}`}>
            {property.occupancy_rate.toFixed(0)}%
          </div>
          <div className="text-xs text-gray-500">稼働率</div>
        </div>
        <div className="bg-gray-50 rounded-md p-2">
          <div className="text-sm font-bold text-blue-600 truncate">
            {formatCurrency(property.monthly_income)}
          </div>
          <div className="text-xs text-gray-500">当月収入</div>
        </div>
      </div>

      <div className="mt-3 flex items-center justify-between text-xs text-gray-500">
        <span>
          入居: {property.occupied_rooms}/{property.total_rooms}部屋
        </span>
        {!property.is_active && (
          <span className="badge-gray">運用停止</span>
        )}
      </div>
    </Link>
  );
}

// ============================================================
//  物件管理ページ
// ============================================================
export default function PropertiesPage() {
  const [properties, setProperties] = useState<PropertyListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<"all" | "owned" | "leased">("all");
  const [showInactive, setShowInactive] = useState(false);

  useEffect(() => {
    const fetchProperties = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await propertiesApi.list({
          type: typeFilter !== "all" ? typeFilter : undefined,
          include_inactive: showInactive,
        });
        setProperties(Array.isArray(data) ? data : []);
      } catch (err) {
        if (err instanceof ApiClientError) {
          if (err.status === 401) {
            window.location.href = "/login";
            return;
          }
          setError(err.detail);
        } else {
          setError("物件一覧の読み込みに失敗しました");
        }
      } finally {
        setLoading(false);
      }
    };

    fetchProperties();
  }, [typeFilter, showInactive]);

  // 集計
  const totalRooms = properties.reduce((s, p) => s + (p.total_rooms ?? 0), 0);
  const totalOccupied = properties.reduce((s, p) => s + (p.occupied_rooms ?? 0), 0);
  const totalIncome = properties.reduce((s, p) => s + (p.monthly_income ?? 0), 0);
  const overallRate = totalRooms > 0 ? (totalOccupied / totalRooms) * 100 : 0;

  return (
    <div className="space-y-6">
      {/* ページヘッダー */}
      <div className="page-header">
        <div>
          <h1 className="page-title">物件管理</h1>
          <p className="page-subtitle">
            {properties.length}件の物件 / 総{totalRooms}部屋
          </p>
        </div>
        <Link href="/properties/new" className="btn btn-primary">
          ＋ 物件を登録
        </Link>
      </div>

      {/* サマリーカード */}
      {!loading && properties.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="stat-card">
            <p className="stat-label">物件数</p>
            <p className="stat-value">{properties.length}件</p>
          </div>
          <div className="stat-card">
            <p className="stat-label">総部屋数</p>
            <p className="stat-value">{totalRooms}部屋</p>
          </div>
          <div className="stat-card">
            <p className="stat-label">総稼働率</p>
            <p
              className={`stat-value ${
                overallRate >= 90
                  ? "text-green-600"
                  : overallRate >= 70
                    ? "text-yellow-600"
                    : "text-red-600"
              }`}
            >
              {totalRooms > 0 ? `${overallRate.toFixed(1)}%` : "—"}
            </p>
            <p className="stat-change text-gray-500">
              {totalOccupied}/{totalRooms}部屋
            </p>
          </div>
          <div className="stat-card">
            <p className="stat-label">当月収入合計</p>
            <p className="stat-value text-blue-600 text-lg">
              {formatCurrency(totalIncome)}
            </p>
          </div>
        </div>
      )}

      {/* フィルター */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex rounded-md border border-gray-300 overflow-hidden text-sm">
          {[
            { value: "all", label: "すべて" },
            { value: "owned", label: "購入物件" },
            { value: "leased", label: "賃貸転貸" },
          ].map(({ value, label }) => (
            <button
              key={value}
              onClick={() => setTypeFilter(value as "all" | "owned" | "leased")}
              className={[
                "px-4 py-2 font-medium transition-colors",
                typeFilter === value
                  ? "bg-blue-600 text-white"
                  : "bg-white text-gray-700 hover:bg-gray-50",
              ].join(" ")}
            >
              {label}
            </button>
          ))}
        </div>

        <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={showInactive}
            onChange={(e) => setShowInactive(e.target.checked)}
            className="rounded border-gray-300 text-blue-600"
          />
          <span>運用停止物件も表示</span>
        </label>
      </div>

      {/* エラー */}
      {error && (
        <div className="alert-error">
          <span>⚠️</span>
          <div>
            <p className="font-medium">エラー</p>
            <p className="text-sm mt-0.5">{error}</p>
          </div>
        </div>
      )}

      {/* ローディング */}
      {loading && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="card p-5 animate-pulse">
              <div className="h-5 bg-gray-200 rounded w-3/4 mb-2"></div>
              <div className="h-3 bg-gray-100 rounded w-1/2 mb-4"></div>
              <div className="grid grid-cols-3 gap-3">
                {Array.from({ length: 3 }).map((_, j) => (
                  <div key={j} className="bg-gray-100 rounded-md p-2 h-12"></div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* 物件カードグリッド */}
      {!loading && !error && (
        <>
          {properties.length === 0 ? (
            <div className="card">
              <div className="empty-state">
                <div className="empty-state-icon">🏢</div>
                <h3 className="empty-state-title">物件が登録されていません</h3>
                <p className="empty-state-description mb-4">
                  最初の物件を登録してシェアハウス管理を始めましょう
                </p>
                <Link href="/properties/new" className="btn btn-primary">
                  ＋ 物件を登録する
                </Link>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {properties.map((property) => (
                <PropertyCard key={property.id} property={property} />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
