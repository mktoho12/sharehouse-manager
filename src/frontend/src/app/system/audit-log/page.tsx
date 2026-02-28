"use client";

import { useEffect, useState, useCallback } from "react";
import { systemApi, ApiClientError } from "@/lib/api-client";
import type { AuditLogResponse, AuditLogListResponse } from "@/types/api";
import { Pagination } from "@/components/DataTable";

const ACTION_TYPE_LABELS: Record<string, string> = {
  view: "閲覧",
  create: "作成",
  update: "更新",
  delete: "削除",
  login: "ログイン",
  logout: "ログアウト",
  export: "エクスポート",
  backup: "バックアップ",
};

const ACTION_BADGE_CLASS: Record<string, string> = {
  view: "badge-gray",
  create: "badge-green",
  update: "badge-blue",
  delete: "badge-red",
  login: "badge-purple",
  logout: "badge-gray",
  export: "badge-orange",
  backup: "badge-yellow",
};

const PER_PAGE = 100;

export default function AuditLogPage() {
  const [data, setData] = useState<AuditLogListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [entityType, setEntityType] = useState("");
  const [actionType, setActionType] = useState("");

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await systemApi.auditLogs({
        entity_type: entityType || undefined,
        action_type: actionType || undefined,
        page,
      });
      setData(res);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        window.location.href = "/login";
        return;
      }
      setError("監査ログの取得に失敗しました");
    } finally {
      setLoading(false);
    }
  }, [page, entityType, actionType]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  const handleFilterChange = () => setPage(1);

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <h1 className="page-title">監査ログ</h1>
          <p className="page-subtitle">
            個人情報へのアクセスと変更操作の記録
          </p>
        </div>
      </div>

      {/* フィルター */}
      <div className="flex flex-wrap gap-3">
        <select
          value={entityType}
          onChange={(e) => {
            setEntityType(e.target.value);
            handleFilterChange();
          }}
          className="form-select text-sm py-1.5 max-w-[200px]"
        >
          <option value="">すべてのエンティティ</option>
          <option value="Tenant">住人</option>
          <option value="RentPayment">入金</option>
          <option value="Property">物件</option>
          <option value="Expense">経費</option>
          <option value="Lease">契約</option>
          <option value="AuditLog">監査ログ</option>
        </select>

        <select
          value={actionType}
          onChange={(e) => {
            setActionType(e.target.value);
            handleFilterChange();
          }}
          className="form-select text-sm py-1.5 max-w-[180px]"
        >
          <option value="">すべての操作</option>
          {Object.entries(ACTION_TYPE_LABELS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </div>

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
                <th>日時</th>
                <th>操作</th>
                <th>対象</th>
                <th>変更内容</th>
              </tr>
            </thead>
            <tbody className="bg-white">
              {loading ? (
                Array.from({ length: 10 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    {Array.from({ length: 4 }).map((_, j) => (
                      <td key={j} className="px-4 py-3">
                        <div className="h-4 bg-gray-200 rounded w-3/4"></div>
                      </td>
                    ))}
                  </tr>
                ))
              ) : !data || data.logs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="text-center py-16">
                    <div className="empty-state">
                      <div className="empty-state-icon">📋</div>
                      <h3 className="empty-state-title">ログがありません</h3>
                    </div>
                  </td>
                </tr>
              ) : (
                data.logs.map((log) => (
                  <AuditLogRow key={log.id} log={log} />
                ))
              )}
            </tbody>
          </table>
        </div>
        {data && data.total > PER_PAGE && (
          <Pagination
            currentPage={page}
            totalItems={data.total}
            perPage={PER_PAGE}
            onPageChange={setPage}
          />
        )}
      </div>

      <p className="text-xs text-gray-400 text-center">
        ⚠ 監査ログは削除・改ざんできません（個人情報保護法対応）
      </p>
    </div>
  );
}

function AuditLogRow({ log }: { log: AuditLogResponse }) {
  const [expanded, setExpanded] = useState(false);
  const date = new Date(log.created_at);
  const dateStr = `${date.toLocaleDateString("ja-JP")} ${date.toLocaleTimeString("ja-JP", { hour: "2-digit", minute: "2-digit" })}`;

  return (
    <>
      <tr
        className="cursor-pointer hover:bg-gray-50"
        onClick={() => setExpanded((v) => !v)}
      >
        <td className="text-xs font-mono text-gray-500 whitespace-nowrap">
          {dateStr}
        </td>
        <td>
          <span
            className={ACTION_BADGE_CLASS[log.action_type] ?? "badge-gray"}
          >
            {ACTION_TYPE_LABELS[log.action_type] ?? log.action_type}
          </span>
        </td>
        <td className="text-sm">
          <span className="text-gray-700">{log.entity_type}</span>
          {log.entity_id && (
            <span className="text-gray-400 ml-1">#{log.entity_id}</span>
          )}
        </td>
        <td className="text-xs text-gray-500 max-w-xs truncate">
          {log.changed_fields || "—"}
        </td>
      </tr>
      {expanded && (log.old_values || log.new_values) && (
        <tr>
          <td colSpan={4} className="bg-gray-50 px-6 py-3">
            <div className="grid grid-cols-2 gap-4 text-xs">
              {log.old_values && (
                <div>
                  <p className="font-semibold text-gray-500 mb-1">変更前</p>
                  <pre className="bg-white border border-gray-200 rounded p-2 overflow-auto text-gray-700 text-xs">
                    {log.old_values}
                  </pre>
                </div>
              )}
              {log.new_values && (
                <div>
                  <p className="font-semibold text-gray-500 mb-1">変更後</p>
                  <pre className="bg-white border border-gray-200 rounded p-2 overflow-auto text-gray-700 text-xs">
                    {log.new_values}
                  </pre>
                </div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
