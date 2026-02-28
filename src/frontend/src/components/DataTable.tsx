"use client";

import { ReactNode } from "react";

// ============================================================
//  型定義
// ============================================================

export interface Column<T> {
  /** カラムヘッダーのラベル */
  header: string;
  /** データキー or カスタムレンダラー */
  accessor: keyof T | ((row: T) => ReactNode);
  /** 右寄せ（金額など） */
  align?: "left" | "center" | "right";
  /** 最小幅 (Tailwind クラス) */
  minWidth?: string;
  /** 省略表示 */
  truncate?: boolean;
  /** ヘッダーの追加クラス */
  headerClassName?: string;
  /** セルの追加クラス */
  cellClassName?: string;
}

export interface DataTableProps<T extends { id?: number | string }> {
  /** テーブルデータ */
  data: T[];
  /** カラム定義 */
  columns: Column<T>[];
  /** 行クリック時のコールバック */
  onRowClick?: (row: T) => void;
  /** ローディング状態 */
  loading?: boolean;
  /** 空の場合のメッセージ */
  emptyMessage?: string;
  /** 空の場合のアイコン */
  emptyIcon?: string;
  /** テーブルの追加クラス */
  className?: string;
  /** 行ごとの追加クラス */
  rowClassName?: (row: T) => string;
  /** キー抽出 */
  keyExtractor?: (row: T, index: number) => string | number;
  /** ローディング行数 */
  loadingRows?: number;
}

// ============================================================
//  ローディング行
// ============================================================
function LoadingRows({
  columns,
  rows = 5,
}: {
  columns: Column<unknown>[];
  rows?: number;
}) {
  return (
    <>
      {Array.from({ length: rows }).map((_, rowIdx) => (
        <tr key={rowIdx} className="animate-pulse">
          {columns.map((_, colIdx) => (
            <td key={colIdx} className="px-4 py-3">
              <div
                className="h-4 bg-gray-200 rounded"
                style={{ width: `${60 + (colIdx % 3) * 15}%` }}
              />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

// ============================================================
//  空状態行
// ============================================================
function EmptyRow({
  columns,
  message,
  icon,
}: {
  columns: Column<unknown>[];
  message: string;
  icon: string;
}) {
  return (
    <tr>
      <td colSpan={columns.length} className="px-4 py-12 text-center">
        <div className="empty-state">
          <div className="empty-state-icon">{icon}</div>
          <p className="empty-state-title">{message}</p>
        </div>
      </td>
    </tr>
  );
}

// ============================================================
//  DataTable コンポーネント
// ============================================================
export default function DataTable<T extends { id?: number | string }>({
  data,
  columns,
  onRowClick,
  loading = false,
  emptyMessage = "データがありません",
  emptyIcon = "🔍",
  className = "",
  rowClassName,
  keyExtractor,
  loadingRows = 5,
}: DataTableProps<T>) {
  const getAlignClass = (align?: string) => {
    switch (align) {
      case "center":
        return "text-center";
      case "right":
        return "text-right";
      default:
        return "text-left";
    }
  };

  const getCellValue = (
    row: T,
    accessor: Column<T>["accessor"]
  ): ReactNode => {
    if (typeof accessor === "function") {
      return accessor(row);
    }
    const value = row[accessor];
    if (value === null || value === undefined) return "—";
    if (typeof value === "boolean") return value ? "はい" : "いいえ";
    return String(value);
  };

  const getRowKey = (row: T, index: number): string | number => {
    if (keyExtractor) return keyExtractor(row, index);
    return row.id ?? index;
  };

  return (
    <div className={`table-container ${className}`}>
      <table className="table">
        {/* ヘッダー */}
        <thead>
          <tr>
            {columns.map((col, idx) => (
              <th
                key={idx}
                className={[
                  getAlignClass(col.align),
                  col.minWidth ?? "",
                  col.headerClassName ?? "",
                ]
                  .filter(Boolean)
                  .join(" ")}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>

        {/* ボディ */}
        <tbody className="bg-white divide-y divide-gray-100">
          {loading ? (
            <LoadingRows
              columns={columns as Column<unknown>[]}
              rows={loadingRows}
            />
          ) : data.length === 0 ? (
            <EmptyRow
              columns={columns as Column<unknown>[]}
              message={emptyMessage}
              icon={emptyIcon}
            />
          ) : (
            data.map((row, index) => (
              <tr
                key={getRowKey(row, index)}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={[
                  onRowClick ? "cursor-pointer hover:bg-blue-50/40" : "hover:bg-gray-50",
                  rowClassName ? rowClassName(row) : "",
                  "border-b border-gray-100 transition-colors duration-100",
                ]
                  .filter(Boolean)
                  .join(" ")}
              >
                {columns.map((col, colIdx) => (
                  <td
                    key={colIdx}
                    className={[
                      "px-4 py-3",
                      getAlignClass(col.align),
                      col.truncate ? "max-w-xs truncate" : "",
                      col.cellClassName ?? "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                  >
                    {getCellValue(row, col.accessor)}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

// ============================================================
//  ページネーション
// ============================================================
interface PaginationProps {
  currentPage: number;
  totalItems: number;
  perPage: number;
  onPageChange: (page: number) => void;
}

export function Pagination({
  currentPage,
  totalItems,
  perPage,
  onPageChange,
}: PaginationProps) {
  const totalPages = Math.ceil(totalItems / perPage);
  if (totalPages <= 1) return null;

  const start = (currentPage - 1) * perPage + 1;
  const end = Math.min(currentPage * perPage, totalItems);

  // 表示するページ番号の計算（最大 7 個）
  const getPageNumbers = () => {
    const pages: (number | "...")[] = [];
    if (totalPages <= 7) {
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    }
    pages.push(1);
    if (currentPage > 3) pages.push("...");
    for (
      let i = Math.max(2, currentPage - 1);
      i <= Math.min(totalPages - 1, currentPage + 1);
      i++
    ) {
      pages.push(i);
    }
    if (currentPage < totalPages - 2) pages.push("...");
    pages.push(totalPages);
    return pages;
  };

  return (
    <div className="flex items-center justify-between px-4 py-3 bg-white border-t border-gray-200">
      <div className="text-sm text-gray-500">
        {totalItems.toLocaleString()} 件中 {start}〜{end} 件を表示
      </div>
      <div className="flex items-center gap-1">
        <button
          onClick={() => onPageChange(currentPage - 1)}
          disabled={currentPage === 1}
          className="btn btn-secondary btn-sm disabled:opacity-40"
        >
          ‹ 前へ
        </button>

        {getPageNumbers().map((page, idx) =>
          page === "..." ? (
            <span key={`ellipsis-${idx}`} className="px-2 text-gray-400">
              …
            </span>
          ) : (
            <button
              key={page}
              onClick={() => onPageChange(page as number)}
              className={[
                "btn btn-sm w-9",
                page === currentPage ? "btn-primary" : "btn-secondary",
              ].join(" ")}
            >
              {page}
            </button>
          )
        )}

        <button
          onClick={() => onPageChange(currentPage + 1)}
          disabled={currentPage === totalPages}
          className="btn btn-secondary btn-sm disabled:opacity-40"
        >
          次へ ›
        </button>
      </div>
    </div>
  );
}

// ============================================================
//  ステータスバッジ
// ============================================================
export function StatusBadge({ status }: { status: string }) {
  const badgeClasses: Record<string, string> = {
    // 部屋
    vacant: "badge-green",
    occupied: "badge-blue",
    partial: "badge-cyan",
    maintenance: "badge-yellow",
    // 家賃
    paid: "badge-green",
    partial_billing: "badge-yellow",
    unpaid: "badge-red",
    // 住人
    active: "badge-blue",
    moved_out: "badge-gray",
    // 物件
    owned: "badge-blue",
    leased: "badge-purple",
    // ルームタイプ
    private: "badge-blue",
    dormitory: "badge-orange",
    // 契約
    ordinary: "badge-gray",
    fixed_term: "badge-cyan",
  };

  const labels: Record<string, string> = {
    vacant: "空室",
    occupied: "入居中",
    partial: "一部入居",
    maintenance: "メンテナンス",
    paid: "入金済",
    partial_billing: "一部入金",
    unpaid: "未入金",
    active: "入居中",
    moved_out: "退去済",
    owned: "購入物件",
    leased: "賃貸転貸",
    private: "個室",
    dormitory: "ドミトリー",
    ordinary: "普通借家",
    fixed_term: "定期借家",
  };

  // partial は billing と room で異なるので context で判断
  const normalizedStatus = status === "partial" ? "partial" : status;

  return (
    <span className={badgeClasses[normalizedStatus] ?? "badge-gray"}>
      {labels[normalizedStatus] ?? status}
    </span>
  );
}

// ============================================================
//  請求ステータスバッジ（専用）
// ============================================================
export function BillingStatusBadge({ status }: { status: string }) {
  const map: Record<string, { cls: string; label: string }> = {
    paid: { cls: "badge-green", label: "入金済" },
    partial: { cls: "badge-yellow", label: "一部入金" },
    unpaid: { cls: "badge-red", label: "未入金" },
  };
  const item = map[status] ?? { cls: "badge-gray", label: status };
  return <span className={item.cls}>{item.label}</span>;
}
