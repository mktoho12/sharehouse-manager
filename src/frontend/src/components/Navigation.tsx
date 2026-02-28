"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { authApi } from "@/lib/api-client";

interface NavItem {
  href: string;
  label: string;
  icon: string;
  matchPrefix?: string;
  badge?: number;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "ダッシュボード", icon: "🏠", matchPrefix: "/" },
  {
    href: "/properties",
    label: "物件管理",
    icon: "🏢",
    matchPrefix: "/properties",
  },
  {
    href: "/tenants",
    label: "住人管理",
    icon: "👤",
    matchPrefix: "/tenants",
  },
  {
    href: "/rent",
    label: "家賃管理",
    icon: "💴",
    matchPrefix: "/rent",
  },
  {
    href: "/finance",
    label: "財務管理",
    icon: "📊",
    matchPrefix: "/finance",
  },
];

const SYSTEM_ITEMS: NavItem[] = [
  {
    href: "/system/settings",
    label: "システム設定",
    icon: "⚙️",
    matchPrefix: "/system",
  },
];

export default function Navigation() {
  const pathname = usePathname();
  const router = useRouter();
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const isActive = (item: NavItem) => {
    if (item.href === "/") {
      return pathname === "/";
    }
    return pathname.startsWith(item.matchPrefix ?? item.href);
  };

  const handleLogout = async () => {
    if (!confirm("ログアウトしますか？")) return;
    setIsLoggingOut(true);
    try {
      await authApi.logout();
    } catch {
      // セッション切れ等の場合もログインページへ
    } finally {
      setIsLoggingOut(false);
      router.push("/login");
    }
  };

  const closeMobileMenu = () => setIsMobileMenuOpen(false);

  return (
    <>
      {/* デスクトップ サイドバー */}
      <aside
        className="hidden lg:flex lg:flex-col lg:w-60 lg:fixed lg:inset-y-0 lg:z-10"
        aria-label="サイドナビゲーション"
      >
        <div className="flex flex-col flex-1 min-h-0 bg-white border-r border-gray-200">
          {/* ロゴ */}
          <div className="flex items-center h-16 px-5 border-b border-gray-200 flex-shrink-0">
            <Link href="/" className="flex items-center gap-2 group">
              <span className="text-2xl" aria-hidden="true">🏡</span>
              <div>
                <div className="text-sm font-bold text-gray-900 leading-tight">
                  シェアハウス
                </div>
                <div className="text-xs text-gray-500 leading-tight">
                  管理システム
                </div>
              </div>
            </Link>
          </div>

          {/* メインナビゲーション */}
          <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
            {NAV_ITEMS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={isActive(item) ? "nav-link-active" : "nav-link"}
                aria-current={isActive(item) ? "page" : undefined}
              >
                <span className="text-base w-5 text-center flex-shrink-0" aria-hidden="true">
                  {item.icon}
                </span>
                <span className="flex-1">{item.label}</span>
                {item.badge && item.badge > 0 ? (
                  <span className="ml-auto badge-red text-xs">
                    {item.badge}
                  </span>
                ) : null}
              </Link>
            ))}

            {/* システムメニュー */}
            <div className="pt-4 mt-3 border-t border-gray-200 space-y-0.5">
              <p className="px-3 py-1 text-xs font-semibold text-gray-400 uppercase tracking-wider">
                システム
              </p>
              {SYSTEM_ITEMS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={isActive(item) ? "nav-link-active" : "nav-link"}
                  aria-current={isActive(item) ? "page" : undefined}
                >
                  <span className="text-base w-5 text-center flex-shrink-0" aria-hidden="true">
                    {item.icon}
                  </span>
                  <span>{item.label}</span>
                </Link>
              ))}
            </div>
          </nav>

          {/* ログアウト */}
          <div className="flex-shrink-0 px-3 py-4 border-t border-gray-200">
            <button
              onClick={handleLogout}
              disabled={isLoggingOut}
              className="nav-link w-full text-left text-red-600 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
              aria-label="ログアウト"
            >
              <span className="text-base w-5 text-center flex-shrink-0" aria-hidden="true">
                🚪
              </span>
              <span>{isLoggingOut ? "ログアウト中..." : "ログアウト"}</span>
            </button>
          </div>
        </div>
      </aside>

      {/* モバイル ヘッダー */}
      <div className="lg:hidden sticky top-0 z-10 bg-white border-b border-gray-200">
        <div className="flex items-center justify-between h-14 px-4">
          <Link href="/" className="flex items-center gap-2">
            <span className="text-xl" aria-hidden="true">
              🏡
            </span>
            <span className="text-sm font-bold text-gray-900">
              シェアハウス管理
            </span>
          </Link>
          <button
            onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
            className="p-2 rounded-md text-gray-500 hover:text-gray-700 hover:bg-gray-100 transition-colors"
            aria-expanded={isMobileMenuOpen}
            aria-label={isMobileMenuOpen ? "メニューを閉じる" : "メニューを開く"}
            aria-controls="mobile-menu"
          >
            {isMobileMenuOpen ? (
              <svg
                className="w-5 h-5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                aria-hidden="true"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            ) : (
              <svg
                className="w-5 h-5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                aria-hidden="true"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M4 6h16M4 12h16M4 18h16"
                />
              </svg>
            )}
          </button>
        </div>

        {/* モバイルメニュー */}
        {isMobileMenuOpen && (
          <nav
            id="mobile-menu"
            className="px-3 pb-3 bg-white border-b border-gray-200 space-y-0.5"
            aria-label="モバイルナビゲーション"
          >
            {NAV_ITEMS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={closeMobileMenu}
                className={isActive(item) ? "nav-link-active" : "nav-link"}
                aria-current={isActive(item) ? "page" : undefined}
              >
                <span aria-hidden="true">{item.icon}</span>
                <span>{item.label}</span>
              </Link>
            ))}
            <div className="pt-2 border-t border-gray-200 space-y-0.5">
              {SYSTEM_ITEMS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={closeMobileMenu}
                  className={isActive(item) ? "nav-link-active" : "nav-link"}
                >
                  <span aria-hidden="true">{item.icon}</span>
                  <span>{item.label}</span>
                </Link>
              ))}
              <button
                onClick={handleLogout}
                disabled={isLoggingOut}
                className="nav-link w-full text-left text-red-600 hover:bg-red-50 disabled:opacity-50"
              >
                <span aria-hidden="true">🚪</span>
                <span>{isLoggingOut ? "ログアウト中..." : "ログアウト"}</span>
              </button>
            </div>
          </nav>
        )}
      </div>
    </>
  );
}
