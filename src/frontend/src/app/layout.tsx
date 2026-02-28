import type { Metadata } from "next";
import "./globals.css";
import Navigation from "@/components/Navigation";

export const metadata: Metadata = {
  title: {
    default: "シェアハウス管理システム",
    template: "%s | シェアハウス管理システム",
  },
  description:
    "シェアハウスを複数物件運営する個人管理人のための業務管理システム",
  robots: {
    // 管理システムのため検索エンジンにインデックスさせない
    index: false,
    follow: false,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ja">
      <body className="bg-gray-50 text-gray-900">
        {/* サイドバー（ナビゲーション）*/}
        <Navigation />

        {/* メインコンテンツ */}
        <div className="lg:pl-60">
          {/* コンテンツエリア */}
          <main className="min-h-screen">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 lg:py-8">
              {children}
            </div>
          </main>

          {/* フッター */}
          <footer className="border-t border-gray-200 bg-white">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
              <p className="text-xs text-gray-400 text-center">
                シェアハウス管理基幹システム &mdash; 個人情報・金融データは厳重に管理されています
              </p>
            </div>
          </footer>
        </div>
      </body>
    </html>
  );
}
