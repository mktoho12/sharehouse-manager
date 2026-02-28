import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // ─────────────────────────────────────────────────────────────────
  //  スタンドアロン出力モード（Docker イメージサイズ最小化）
  //
  //  standalone モードでビルドすると:
  //    - .next/standalone/ に最小 Node.js サーバーが生成される
  //    - node_modules の必要な部分のみがコピーされる
  //    - Dockerfile.frontend の runner ステージで server.js を直接実行可能
  //
  //  本番 Docker ビルドで有効化（開発時は通常モードで動作する）
  // ─────────────────────────────────────────────────────────────────
  output: "standalone",

  // ─────────────────────────────────────────────────────────────────
  //  バックエンド API へのプロキシ設定
  //
  //  クライアントサイドからの API リクエストを Next.js を経由して
  //  バックエンド（FastAPI）に転送する。
  //
  //  環境ごとの動作:
  //    - 開発環境: Next.js devserver がリクエストを localhost:8000 に転送
  //    - Docker 環境: Nginx が /api/* を backend:8000 に転送
  //      （この rewrites は Nginx が代わりに処理するため実質不使用）
  // ─────────────────────────────────────────────────────────────────
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.BACKEND_URL ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },

  // ─────────────────────────────────────────────────────────────────
  //  セキュリティヘッダー設定
  //
  //  全レスポンスにセキュリティヘッダーを付与する。
  //  Nginx 側でも同様のヘッダーを設定しているが、
  //  Next.js 単体で実行する場合も保護される。
  // ─────────────────────────────────────────────────────────────────
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          // クリックジャッキング対策
          {
            key: "X-Frame-Options",
            value: "DENY",
          },
          // MIME タイプスニッフィング対策
          {
            key: "X-Content-Type-Options",
            value: "nosniff",
          },
          // XSS フィルター（レガシーブラウザ向け）
          {
            key: "X-XSS-Protection",
            value: "1; mode=block",
          },
          // リファラーポリシー
          {
            key: "Referrer-Policy",
            value: "strict-origin-when-cross-origin",
          },
          // 権限ポリシー（不要なブラウザ API を無効化）
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },

  // ─────────────────────────────────────────────────────────────────
  //  外部イメージの許可設定（必要に応じて追加）
  //  例: 領収書画像を外部 CDN から表示する場合
  // ─────────────────────────────────────────────────────────────────
  images: {
    // ローカルのみ（外部 CDN 不使用）
    unoptimized: false,
  },
};

export default nextConfig;
