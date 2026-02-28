/**
 * jest.config.ts — Jest 設定（Next.js / React Testing Library）
 *
 * テスト方針:
 *   - Next.js の App Router に対応した jest-environment-jsdom を使用
 *   - TypeScript サポートのために ts-jest / babel-jest を設定
 *   - src/frontend/src のパスエイリアス (@/) を解決
 *   - カバレッジは src/frontend/src/components/ を対象
 */

import type { Config } from "jest";
import nextJest from "next/jest.js";

// next.config を参照して Next.js 用の設定を生成
const createJestConfig = nextJest({
  dir: "./src/frontend",
});

const config: Config = {
  // テスト環境: ブラウザ API をシミュレートする jsdom
  testEnvironment: "jest-environment-jsdom",

  // セットアップファイル（@testing-library/jest-dom を extends）
  setupFilesAfterFramework: ["<rootDir>/tests/frontend/setup.ts"],

  // テストファイルの探索パターン
  testMatch: [
    "<rootDir>/tests/frontend/**/*.test.{ts,tsx}",
    "<rootDir>/tests/frontend/**/*.spec.{ts,tsx}",
  ],

  // モジュール解決: Next.js の @ パスエイリアスを解決
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/frontend/src/$1",
    // CSS/画像等のスタブ
    "\\.(css|scss|sass)$": "identity-obj-proxy",
    "\\.(png|jpg|jpeg|gif|svg|ico)$": "<rootDir>/tests/frontend/__mocks__/fileMock.ts",
  },

  // TypeScript の変換設定
  transform: {
    "^.+\\.(ts|tsx)$": [
      "babel-jest",
      {
        presets: [
          "next/babel",
          "@babel/preset-typescript",
        ],
      },
    ],
  },

  // カバレッジ対象
  collectCoverageFrom: [
    "src/frontend/src/components/**/*.{ts,tsx}",
    "src/frontend/src/lib/**/*.{ts,tsx}",
    "!src/frontend/src/**/*.d.ts",
    "!src/frontend/src/**/index.ts",
  ],

  // カバレッジレポート形式
  coverageReporters: ["text", "lcov", "html"],

  // カバレッジしきい値
  coverageThreshold: {
    global: {
      branches: 60,
      functions: 70,
      lines: 70,
      statements: 70,
    },
  },

  // タイムアウト設定（非同期テスト用）
  testTimeout: 10000,

  // グローバルモック
  globals: {
    "ts-jest": {
      tsconfig: "<rootDir>/src/frontend/tsconfig.json",
    },
  },
};

// createJestConfig は Next.js の設定を非同期でマージする
export default createJestConfig(config);
