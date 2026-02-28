"use client";

import { useEffect, useState } from "react";
import type { Metadata } from "next";
import { systemApi, formatCurrency, ApiClientError } from "@/lib/api-client";
import type { SystemConfigsResponse, SystemConfigUpdate } from "@/types/api";

// ============================================================
//  システム設定ページ
// ============================================================
export default function SystemSettingsPage() {
  const [settings, setSettings] = useState<SystemConfigsResponse | null>(null);
  const [form, setForm] = useState<SystemConfigUpdate>({
    rent_due_day: 25,
    alert_overdue_days: 5,
    session_timeout_minutes: 60,
    backup_reminder_days: 7,
    fiscal_year_start_month: 1,
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    const fetchSettings = async () => {
      try {
        const res = await systemApi.settings();
        setSettings(res);
        const configs = res.configs as Record<string, number>;
        setForm({
          rent_due_day: configs.rent_due_day ?? 25,
          alert_overdue_days: configs.alert_overdue_days ?? 5,
          session_timeout_minutes: configs.session_timeout_minutes ?? 60,
          backup_reminder_days: configs.backup_reminder_days ?? 7,
          fiscal_year_start_month: configs.fiscal_year_start_month ?? 1,
        });
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          window.location.href = "/login";
          return;
        }
        setError("設定の読み込みに失敗しました");
      } finally {
        setLoading(false);
      }
    };
    fetchSettings();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      await systemApi.updateSettings(form);
      setSuccess("設定を保存しました");
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.detail);
      } else {
        setError("設定の保存に失敗しました");
      }
    } finally {
      setSaving(false);
    }
  };

  const handleBackup = () => {
    window.open("/api/v1/system/backup", "_blank");
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="spinner w-10 h-10"></div>
      </div>
    );
  }

  return (
    <div className="space-y-8 max-w-2xl">
      {/* ページヘッダー */}
      <div>
        <h1 className="page-title">システム設定</h1>
        <p className="page-subtitle">アプリケーションの動作設定を管理します</p>
      </div>

      {/* アラート */}
      {error && (
        <div className="alert-error">
          <span>⚠️</span>
          <p>{error}</p>
        </div>
      )}
      {success && (
        <div className="alert-success">
          <span>✅</span>
          <p>{success}</p>
        </div>
      )}

      {/* システム情報 */}
      {settings && (
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-gray-900 mb-4">
            システム情報
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-sm">
            <div>
              <p className="text-xs text-gray-500">DBファイルサイズ</p>
              <p className="font-medium">
                {settings.db_file_size_mb.toFixed(2)} MB
              </p>
            </div>
            <div>
              <p className="text-xs text-gray-500">監査ログ件数</p>
              <p className="font-medium">
                {settings.audit_log_count.toLocaleString()} 件
              </p>
            </div>
            <div>
              <p className="text-xs text-gray-500">最終バックアップ</p>
              <p className="font-medium">
                {settings.last_backup_at
                  ? new Date(settings.last_backup_at).toLocaleDateString("ja-JP")
                  : "未実施"}
              </p>
            </div>
          </div>
          <div className="mt-4 pt-4 border-t border-gray-100">
            <button onClick={handleBackup} className="btn btn-secondary btn-sm">
              💾 DBバックアップをダウンロード
            </button>
          </div>
        </div>
      )}

      {/* 設定フォーム */}
      <form onSubmit={handleSave} className="card p-5 space-y-6">
        <h2 className="text-sm font-semibold text-gray-900">
          動作設定
        </h2>

        <div>
          <label className="form-label" htmlFor="rent_due_day">
            家賃支払期限日（毎月何日）
          </label>
          <input
            id="rent_due_day"
            type="number"
            min={1}
            max={28}
            required
            value={form.rent_due_day}
            onChange={(e) =>
              setForm((f) => ({ ...f, rent_due_day: Number(e.target.value) }))
            }
            className="form-input max-w-xs"
          />
          <p className="form-hint">毎月この日が家賃の支払期限になります（1〜28）</p>
        </div>

        <div>
          <label className="form-label" htmlFor="alert_overdue_days">
            延滞アラート発生日数
          </label>
          <input
            id="alert_overdue_days"
            type="number"
            min={0}
            max={30}
            required
            value={form.alert_overdue_days}
            onChange={(e) =>
              setForm((f) => ({ ...f, alert_overdue_days: Number(e.target.value) }))
            }
            className="form-input max-w-xs"
          />
          <p className="form-hint">期限超過から何日後にアラートを表示するか（0〜30）</p>
        </div>

        <div>
          <label className="form-label" htmlFor="session_timeout_minutes">
            セッションタイムアウト（分）
          </label>
          <input
            id="session_timeout_minutes"
            type="number"
            min={5}
            max={480}
            required
            value={form.session_timeout_minutes}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                session_timeout_minutes: Number(e.target.value),
              }))
            }
            className="form-input max-w-xs"
          />
          <p className="form-hint">無操作でセッションが切れるまでの時間（5〜480分）</p>
        </div>

        <div>
          <label className="form-label" htmlFor="backup_reminder_days">
            バックアップ促進通知間隔（日）
          </label>
          <input
            id="backup_reminder_days"
            type="number"
            min={1}
            max={90}
            required
            value={form.backup_reminder_days}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                backup_reminder_days: Number(e.target.value),
              }))
            }
            className="form-input max-w-xs"
          />
          <p className="form-hint">バックアップを促す通知の間隔（1〜90日）</p>
        </div>

        <div>
          <label className="form-label" htmlFor="fiscal_year_start_month">
            会計年度開始月
          </label>
          <select
            id="fiscal_year_start_month"
            value={form.fiscal_year_start_month}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                fiscal_year_start_month: Number(e.target.value),
              }))
            }
            className="form-select max-w-xs"
          >
            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
              <option key={m} value={m}>
                {m}月
              </option>
            ))}
          </select>
          <p className="form-hint">確定申告の対象年度の開始月（通常は1月）</p>
        </div>

        <div className="flex gap-3 pt-2 border-t border-gray-100">
          <button
            type="submit"
            disabled={saving}
            className="btn btn-primary"
          >
            {saving ? "保存中..." : "設定を保存"}
          </button>
        </div>
      </form>

      {/* 監査ログリンク */}
      <div className="card p-5">
        <h2 className="text-sm font-semibold text-gray-900 mb-2">
          監査ログ
        </h2>
        <p className="text-xs text-gray-500 mb-3">
          個人情報へのアクセスや変更操作の記録を確認できます。
        </p>
        <a
          href="/system/audit-log"
          className="btn btn-secondary btn-sm"
        >
          📋 監査ログを確認する
        </a>
      </div>
    </div>
  );
}
