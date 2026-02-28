"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import type { Metadata } from "next";
import { authApi, ApiClientError } from "@/lib/api-client";

// ============================================================
//  ログインページ
// ============================================================
export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 既にログイン済みの場合はダッシュボードへ
  useEffect(() => {
    authApi
      .me()
      .then(() => router.replace("/"))
      .catch(() => {
        /* 未ログイン: そのまま表示 */
      });
  }, [router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      await authApi.login({ username, password });
      router.push("/");
    } catch (err) {
      if (err instanceof ApiClientError) {
        switch (err.status) {
          case 401:
            setError("ユーザー名またはパスワードが正しくありません");
            break;
          case 423:
            setError(
              "アカウントがロックされています。しばらく後に再試行してください"
            );
            break;
          default:
            setError(err.detail);
        }
      } else {
        setError("ログインに失敗しました。通信環境を確認してください");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-md">
        {/* ロゴ・タイトル */}
        <div className="text-center mb-8">
          <div className="text-6xl mb-4" aria-hidden="true">
            🏡
          </div>
          <h1 className="text-2xl font-bold text-gray-900">
            シェアハウス管理システム
          </h1>
          <p className="text-sm text-gray-500 mt-2">
            管理者アカウントでログインしてください
          </p>
        </div>

        {/* ログインカード */}
        <div className="card p-8">
          <form onSubmit={handleSubmit} className="space-y-5">
            {error && (
              <div className="alert-error" role="alert">
                <span aria-hidden="true">⚠️</span>
                <p>{error}</p>
              </div>
            )}

            <div>
              <label className="form-label" htmlFor="username">
                ユーザー名
              </label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="form-input"
                placeholder="管理者ユーザー名"
                autoFocus
                disabled={loading}
              />
            </div>

            <div>
              <label className="form-label" htmlFor="password">
                パスワード
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="form-input"
                placeholder="パスワード"
                disabled={loading}
              />
            </div>

            <button
              type="submit"
              disabled={loading || !username || !password}
              className="btn btn-primary w-full"
            >
              {loading ? (
                <>
                  <span className="spinner w-4 h-4"></span>
                  <span>ログイン中...</span>
                </>
              ) : (
                "ログイン"
              )}
            </button>
          </form>
        </div>

        {/* セキュリティ注記 */}
        <p className="text-xs text-gray-400 text-center mt-4">
          🔒 個人情報・金融データを含むシステムです。安全なネットワーク環境でご利用ください
        </p>
      </div>
    </div>
  );
}
