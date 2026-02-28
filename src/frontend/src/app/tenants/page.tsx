"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  tenantsApi,
  propertiesApi,
  formatCurrency,
  ApiClientError,
} from "@/lib/api-client";
import type { TenantListItem, PropertyListItem } from "@/types/api";
import { StatusBadge, Pagination } from "@/components/DataTable";

const PER_PAGE = 50;

// ============================================================
//  住人テーブル行
// ============================================================
function TenantRow({ tenant }: { tenant: TenantListItem }) {
  const router = useRouter();

  return (
    <tr
      onClick={() => router.push(`/tenants/${tenant.id}`)}
      className="cursor-pointer hover:bg-blue-50/50 transition-colors"
    >
      <td>
        <div className="font-medium text-gray-900">{tenant.full_name}</div>
        <div className="text-xs text-gray-500">{tenant.full_name_kana}</div>
      </td>
      <td>
        {tenant.property_name ? (
          <div>
            <div className="text-sm font-medium">{tenant.property_name}</div>
            <div className="text-xs text-gray-500">
              {tenant.room_number ?? "—"}
            </div>
          </div>
        ) : (
          <span className="text-gray-400">—</span>
        )}
      </td>
      <td>
        <StatusBadge status={tenant.status} />
      </td>
      <td className="text-sm text-gray-600">
        {tenant.move_in_date
          ? tenant.move_in_date.replace(/-/g, "/")
          : "—"}
      </td>
      <td className="text-right amount font-medium">
        {tenant.monthly_rent != null
          ? formatCurrency(tenant.monthly_rent)
          : "—"}
      </td>
      <td>
        {tenant.rent_status ? (
          <StatusBadge status={tenant.rent_status} />
        ) : (
          <span className="text-gray-400 text-xs">—</span>
        )}
      </td>
      <td>
        {tenant.overdue_months > 0 ? (
          <span className="badge-red">{tenant.overdue_months}ヶ月</span>
        ) : (
          <span className="text-gray-400 text-xs">—</span>
        )}
      </td>
    </tr>
  );
}

// ============================================================
//  住人管理ページ
// ============================================================
export default function TenantsPage() {
  const [tenants, setTenants] = useState<TenantListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [properties, setProperties] = useState<PropertyListItem[]>([]);

  // フィルター
  const [statusFilter, setStatusFilter] = useState<"active" | "moved_out" | "all">("active");
  const [searchQuery, setSearchQuery] = useState("");
  const [propertyFilter, setPropertyFilter] = useState<number | undefined>();
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  // 物件一覧取得（フィルター用）
  useEffect(() => {
    propertiesApi
      .list({ active: true })
      .then((data) => setProperties(Array.isArray(data) ? data : []))
      .catch(() => setProperties([]));
  }, []);

  // 住人一覧取得
  const fetchTenants = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await tenantsApi.list({
        status: statusFilter,
        q: searchQuery || undefined,
        property_id: propertyFilter,
        page,
      });
      setTenants(res.tenants);
      setTotal(res.total);
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 401) {
          window.location.href = "/login";
          return;
        }
        setError(err.detail);
      } else {
        setError("住人一覧の読み込みに失敗しました");
      }
    } finally {
      setLoading(false);
    }
  }, [statusFilter, searchQuery, propertyFilter, page]);

  useEffect(() => {
    fetchTenants();
  }, [fetchTenants]);

  // フィルター変更時はページをリセット
  const handleStatusChange = (status: typeof statusFilter) => {
    setStatusFilter(status);
    setPage(1);
  };
  const handleSearch = (q: string) => {
    setSearchQuery(q);
    setPage(1);
  };
  const handlePropertyFilter = (id: number | undefined) => {
    setPropertyFilter(id);
    setPage(1);
  };

  const activeCount = statusFilter === "active" ? total : 0;

  return (
    <div className="space-y-6">
      {/* ページヘッダー */}
      <div className="page-header">
        <div>
          <h1 className="page-title">住人管理</h1>
          <p className="page-subtitle">
            {statusFilter === "active"
              ? `入居中の住人 ${total}名`
              : statusFilter === "moved_out"
                ? `退去済み住人 ${total}名`
                : `全住人 ${total}名`}
          </p>
        </div>
        <Link href="/tenants/new" className="btn btn-primary">
          ＋ 住人を登録
        </Link>
      </div>

      {/* フィルターバー */}
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-3">
          {/* ステータスフィルター */}
          <div className="flex rounded-md border border-gray-300 overflow-hidden text-sm">
            {[
              { value: "active", label: "入居中" },
              { value: "moved_out", label: "退去済み" },
              { value: "all", label: "すべて" },
            ].map(({ value, label }) => (
              <button
                key={value}
                onClick={() => handleStatusChange(value as typeof statusFilter)}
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
              handlePropertyFilter(
                e.target.value ? Number(e.target.value) : undefined
              )
            }
            className="form-select text-sm py-1.5 pr-8 max-w-[200px]"
          >
            <option value="">すべての物件</option>
            {properties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          {/* 氏名検索 */}
          <div className="flex-1 min-w-[200px]">
            <input
              type="search"
              placeholder="氏名で検索..."
              value={searchQuery}
              onChange={(e) => handleSearch(e.target.value)}
              className="form-input text-sm py-1.5 w-full"
            />
          </div>
        </div>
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
                <th>氏名</th>
                <th>物件 / 部屋</th>
                <th>ステータス</th>
                <th>入居日</th>
                <th className="text-right">月額家賃</th>
                <th>入金状況</th>
                <th>滞納</th>
              </tr>
            </thead>
            <tbody className="bg-white">
              {loading ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    {Array.from({ length: 7 }).map((_, j) => (
                      <td key={j} className="px-4 py-3">
                        <div className="h-4 bg-gray-200 rounded w-3/4"></div>
                      </td>
                    ))}
                  </tr>
                ))
              ) : tenants.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-16">
                    <div className="empty-state">
                      <div className="empty-state-icon">👤</div>
                      <h3 className="empty-state-title">住人が見つかりません</h3>
                      <p className="empty-state-description">
                        {searchQuery
                          ? "検索条件に一致する住人がいません"
                          : "住人を登録してください"}
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                tenants.map((tenant) => (
                  <TenantRow key={tenant.id} tenant={tenant} />
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* ページネーション */}
        {!loading && total > PER_PAGE && (
          <Pagination
            currentPage={page}
            totalItems={total}
            perPage={PER_PAGE}
            onPageChange={setPage}
          />
        )}
      </div>

      {/* 注記 */}
      <p className="text-xs text-gray-400 text-center">
        ⚠ 住人の個人情報（氏名・連絡先等）へのアクセスは監査ログに記録されます
      </p>
    </div>
  );
}
