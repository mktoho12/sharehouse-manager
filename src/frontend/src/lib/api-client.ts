/**
 * api-client.ts — fetch ベースの型付き API クライアント
 *
 * - バックエンド (http://localhost:8000) へのリクエストは
 *   next.config.ts の rewrites によって /api/* -> http://localhost:8000/api/* にプロキシ
 * - Server Components からはサーバーサイドで直接 API を呼び出し可能
 * - Client Components では通常の fetch / useEffect パターン
 * - Cookie は credentials: "include" で自動送信
 * - エラーは ApiClientError をスロー
 */

import type {
  ApiError,
  AuditLogListResponse,
  AutoBookDepreciationRequest,
  AutoBookDepreciationResponse,
  DashboardResponse,
  DepreciationDetailResponse,
  ExpenseCreate,
  ExpenseResponse,
  ExpenseUpdate,
  FinanceSummaryResponse,
  GenerateBillingRequest,
  GenerateBillingResponse,
  LeaseResponse,
  LeaseUpdateRequest,
  LoginRequest,
  LoginResponse,
  MessageResponse,
  MonthlyTrendResponse,
  MoveOutRequest,
  PasswordChangeRequest,
  PropertyCreate,
  PropertyDetailResponse,
  PropertyListItem,
  PropertyListResponse,
  PropertyResponse,
  PropertyUpdate,
  RentBillingListResponse,
  RentPaymentCreate,
  RentPaymentResponse,
  SystemConfigUpdate,
  SystemConfigsResponse,
  TenantCreate,
  TenantDetailResponse,
  TenantListResponse,
  TenantPaymentHistoryResponse,
  TenantResponse,
  TenantUpdate,
  UsefulLifeResponse,
  VacantRoomItem,
  RoomCreate,
  RoomDetailResponse,
  RoomListItem,
  RoomResponse,
  RoomUpdate,
  DepreciationScheduleResponse,
} from "@/types/api";

// ============================================================
//  エラークラス
// ============================================================
export class ApiClientError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    public readonly raw?: unknown
  ) {
    super(detail);
    this.name = "ApiClientError";
  }
}

// ============================================================
//  ベース設定
// ============================================================

/** サーバーサイドでは環境変数から、クライアントサイドでは相対パスを使用 */
function getBaseUrl(): string {
  if (typeof window === "undefined") {
    // Server Component: バックエンドに直接アクセス
    return process.env.BACKEND_URL ?? "http://localhost:8000";
  }
  // Client Component: Next.js の rewrites 経由
  return "";
}

interface FetchOptions {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  /** Next.js の cache オプション (Server Component 向け) */
  cache?: RequestCache;
  next?: { revalidate?: number | false; tags?: string[] };
}

/** localStorage からトークンを取得 */
function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem("access_token");
  } catch {
    return null;
  }
}

/** localStorage にトークンを保存 */
function storeToken(token: string): void {
  if (typeof window !== "undefined") {
    try {
      localStorage.setItem("access_token", token);
    } catch {
      // プライベートブラウジング等では失敗する場合がある
    }
  }
}

/** localStorage からトークンを削除 */
function clearToken(): void {
  if (typeof window !== "undefined") {
    try {
      localStorage.removeItem("access_token");
    } catch {
      // ignore
    }
  }
}

async function apiFetch<T>(
  path: string,
  options: FetchOptions = {}
): Promise<T> {
  const { method = "GET", body, headers = {}, cache, next } = options;
  const baseUrl = getBaseUrl();
  const url = `${baseUrl}${path}`;

  const fetchHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...headers,
  };

  // Bearer トークンを自動付与
  const token = getStoredToken();
  if (token) {
    fetchHeaders["Authorization"] = `Bearer ${token}`;
  }

  const fetchOptions: RequestInit = {
    method,
    headers: fetchHeaders,
    credentials: "include", // Cookie を自動送信
  };

  if (body !== undefined) {
    fetchOptions.body = JSON.stringify(body);
  }

  if (cache !== undefined) {
    fetchOptions.cache = cache;
  }

  if (next !== undefined) {
    (fetchOptions as { next?: unknown }).next = next;
  }

  const res = await fetch(url, fetchOptions);

  // 204 No Content などボディなし応答
  if (res.status === 204) {
    return undefined as unknown as T;
  }

  let data: unknown;
  const contentType = res.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    data = await res.json();
  } else {
    data = await res.text();
  }

  if (!res.ok) {
    const err = data as ApiError;
    const detail =
      typeof err?.detail === "string"
        ? err.detail
        : Array.isArray(err?.detail)
          ? (err.detail as Array<{ msg: string }>).map((e) => e.msg).join(", ")
          : `HTTP ${res.status}`;
    throw new ApiClientError(res.status, detail, data);
  }

  return data as T;
}

// ============================================================
//  認証 API
// ============================================================
export const authApi = {
  /** ログイン（トークンを自動保存） */
  login: async (payload: LoginRequest): Promise<LoginResponse> => {
    const res = await apiFetch<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: payload,
    });
    if (res.access_token) {
      storeToken(res.access_token);
    }
    return res;
  },

  /** ログアウト（トークンを削除） */
  logout: async (): Promise<MessageResponse> => {
    try {
      return await apiFetch<MessageResponse>("/api/v1/auth/logout", {
        method: "POST",
      });
    } finally {
      clearToken();
    }
  },

  /** パスワード変更 */
  changePassword: (payload: PasswordChangeRequest) =>
    apiFetch<MessageResponse>("/api/v1/auth/password", {
      method: "POST",
      body: payload,
    }),

  /** セッション確認 */
  me: () =>
    apiFetch<LoginResponse>("/api/v1/auth/me", {
      cache: "no-store",
    }),
};

// ============================================================
//  ダッシュボード API
// ============================================================
export const dashboardApi = {
  /** ダッシュボードデータ取得 */
  get: () =>
    apiFetch<DashboardResponse>("/api/v1/dashboard", {
      cache: "no-store",
    }),

  /** 収支トレンド取得 (Chart 用) */
  monthlyTrend: (months = 6) =>
    apiFetch<MonthlyTrendResponse>(
      `/api/v1/finance/monthly-trend?months=${months}`,
      { cache: "no-store" }
    ),
};

// ============================================================
//  物件 API
// ============================================================
export const propertiesApi = {
  /** 物件一覧取得 */
  list: (params?: {
    type?: string;
    active?: boolean;
    include_inactive?: boolean;
    property_type?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.type && params.type !== "all") qs.set("property_type", params.type);
    if (params?.property_type) qs.set("property_type", params.property_type);
    if (params?.include_inactive !== undefined)
      qs.set("include_inactive", String(params.include_inactive));
    else if (params?.active === false)
      qs.set("include_inactive", "true");
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<PropertyListResponse>(`/api/v1/properties${query}`, {
      cache: "no-store",
    }).then((res) => {
      // バックエンドが PropertyListResponse を返す場合と
      // PropertyResponse[] を返す場合の両方に対応
      if (Array.isArray(res)) return res as unknown as PropertyListItem[];
      if (res && "properties" in res) {
        return res.properties as unknown as PropertyListItem[];
      }
      return [] as PropertyListItem[];
    });
  },

  /** 物件一覧（全フィールド）取得 */
  listFull: (params?: { include_inactive?: boolean; property_type?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_inactive) qs.set("include_inactive", "true");
    if (params?.property_type) qs.set("property_type", params.property_type);
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<PropertyListResponse>(`/api/v1/properties${query}`, {
      cache: "no-store",
    });
  },

  /** 物件登録 */
  create: (payload: PropertyCreate) =>
    apiFetch<PropertyResponse>("/api/v1/properties", {
      method: "POST",
      body: payload,
    }),

  /** 物件詳細取得 */
  get: (id: number) =>
    apiFetch<PropertyDetailResponse>(`/api/v1/properties/${id}`, {
      cache: "no-store",
    }),

  /** 物件更新 */
  update: (
    id: number,
    payload: PropertyUpdate,
    regenerateDepreciation = false
  ) => {
    const qs = regenerateDepreciation
      ? "?regenerate_depreciation=true"
      : "";
    return apiFetch<PropertyResponse>(`/api/v1/properties/${id}${qs}`, {
      method: "PUT",
      body: payload,
    });
  },

  /** 物件論理削除（無効化） */
  deactivate: (id: number) =>
    apiFetch<MessageResponse>(`/api/v1/properties/${id}`, {
      method: "DELETE",
    }),

  /** 減価償却スケジュール生成 */
  generateDepreciation: (id: number) =>
    apiFetch<DepreciationScheduleResponse[]>(
      `/api/v1/properties/${id}/depreciation-schedule`,
      { method: "POST" }
    ),

  /** 法定耐用年数取得 */
  usefulLife: (structure: string) =>
    apiFetch<UsefulLifeResponse>(
      `/api/v1/properties/useful-life?structure=${encodeURIComponent(structure)}`
    ),
};

// ============================================================
//  部屋 API
// ============================================================
export const roomsApi = {
  /** 部屋一覧取得（物件別） */
  listByProperty: (propertyId: number) =>
    apiFetch<RoomListItem[]>(`/api/v1/rooms?property_id=${propertyId}`, {
      cache: "no-store",
    }),

  /** 部屋登録 */
  create: (payload: RoomCreate) =>
    apiFetch<RoomResponse>("/api/v1/rooms", {
      method: "POST",
      body: payload,
    }),

  /** 部屋詳細取得 */
  get: (id: number) =>
    apiFetch<RoomDetailResponse>(`/api/v1/rooms/${id}`, {
      cache: "no-store",
    }),

  /** 部屋更新 */
  update: (id: number, payload: RoomUpdate) =>
    apiFetch<RoomResponse>(`/api/v1/rooms/${id}`, {
      method: "PUT",
      body: payload,
    }),

  /** 部屋論理削除 */
  deactivate: (id: number) =>
    apiFetch<MessageResponse>(`/api/v1/rooms/${id}`, {
      method: "DELETE",
    }),

  /** 部屋ステータス更新 */
  updateStatus: (id: number, payload: { status: "vacant" | "maintenance" }) =>
    apiFetch<RoomResponse>(`/api/v1/rooms/${id}/status`, {
      method: "POST",
      body: payload,
    }),

  /** 空室一覧取得 */
  vacant: (propertyId?: number) => {
    const query = propertyId ? `?property_id=${propertyId}` : "";
    return apiFetch<VacantRoomItem[]>(`/api/v1/rooms/vacant${query}`, {
      cache: "no-store",
    });
  },
};

// ============================================================
//  住人 API
// ============================================================
export const tenantsApi = {
  /** 住人一覧取得 */
  list: (params?: {
    status?: string;
    q?: string;
    property_id?: number;
    page?: number;
    per_page?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.q) qs.set("q", params.q);
    if (params?.property_id) qs.set("property_id", String(params.property_id));
    if (params?.page) qs.set("page", String(params.page));
    if (params?.per_page) qs.set("per_page", String(params.per_page));
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<TenantListResponse>(`/api/v1/tenants${query}`, {
      cache: "no-store",
    });
  },

  /** 住人登録（入居手続き） */
  create: (payload: TenantCreate) =>
    apiFetch<TenantDetailResponse>("/api/v1/tenants", {
      method: "POST",
      body: payload,
    }),

  /** 住人詳細取得 */
  get: (id: number) =>
    apiFetch<TenantDetailResponse>(`/api/v1/tenants/${id}`, {
      cache: "no-store",
    }),

  /** 住人情報更新 */
  update: (id: number, payload: TenantUpdate) =>
    apiFetch<TenantResponse>(`/api/v1/tenants/${id}`, {
      method: "PUT",
      body: payload,
    }),

  /** 退去処理 */
  moveOut: (id: number, payload: MoveOutRequest) =>
    apiFetch<MessageResponse>(`/api/v1/tenants/${id}/move-out`, {
      method: "POST",
      body: payload,
    }),

  /** 住人別入金履歴取得 */
  paymentHistory: (id: number, year?: number) => {
    const query = year ? `?year=${year}` : "";
    return apiFetch<TenantPaymentHistoryResponse>(
      `/api/v1/tenants/${id}/payments${query}`,
      { cache: "no-store" }
    );
  },

  /** 契約家賃変更 */
  updateLease: (id: number, payload: LeaseUpdateRequest) =>
    apiFetch<LeaseResponse>(`/api/v1/tenants/${id}/lease`, {
      method: "PATCH",
      body: payload,
    }),
};

// ============================================================
//  家賃管理 API
// ============================================================
export const rentApi = {
  /** 家賃請求一覧取得 */
  billings: (params?: {
    year?: number;
    month?: number;
    property_id?: number;
    status?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.year) qs.set("year", String(params.year));
    if (params?.month) qs.set("month", String(params.month));
    if (params?.property_id)
      qs.set("property_id", String(params.property_id));
    if (params?.status && params.status !== "all")
      qs.set("status", params.status);
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<RentBillingListResponse>(`/api/v1/billings${query}`, {
      cache: "no-store",
    });
  },

  /** 月次家賃請求生成 */
  generate: (payload: GenerateBillingRequest) =>
    apiFetch<GenerateBillingResponse>("/api/v1/billings/generate", {
      method: "POST",
      body: payload,
    }),

  /** 入金登録 */
  addPayment: (billingId: number, payload: RentPaymentCreate) =>
    apiFetch<RentPaymentResponse>(
      `/api/v1/billings/${billingId}/payments`,
      { method: "POST", body: payload }
    ),

  /** 入金取消 */
  cancelPayment: (paymentId: number, reason?: string) =>
    apiFetch<MessageResponse>(`/api/v1/payments/${paymentId}/cancel`, {
      method: "POST",
      body: reason ? { reason } : undefined,
    }),
};

// ============================================================
//  財務 API
// ============================================================
export const financeApi = {
  /** 収支サマリー取得 */
  summary: (params?: { year?: number; property_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.year) qs.set("year", String(params.year));
    if (params?.property_id)
      qs.set("property_id", String(params.property_id));
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<FinanceSummaryResponse>(`/api/v1/finance/summary${query}`, {
      cache: "no-store",
    });
  },

  /** 経費一覧取得 */
  expenses: (params?: {
    year?: number;
    property_id?: number;
    category?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.year) qs.set("year", String(params.year));
    if (params?.property_id)
      qs.set("property_id", String(params.property_id));
    if (params?.category) qs.set("category", params.category);
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<ExpenseResponse[]>(`/api/v1/expenses${query}`, {
      cache: "no-store",
    });
  },

  /** 経費登録 */
  createExpense: (payload: ExpenseCreate) =>
    apiFetch<ExpenseResponse>("/api/v1/expenses", {
      method: "POST",
      body: payload,
    }),

  /** 経費取得 */
  getExpense: (id: number) =>
    apiFetch<ExpenseResponse>(`/api/v1/expenses/${id}`, {
      cache: "no-store",
    }),

  /** 経費更新 */
  updateExpense: (id: number, payload: ExpenseUpdate) =>
    apiFetch<ExpenseResponse>(`/api/v1/expenses/${id}`, {
      method: "PUT",
      body: payload,
    }),

  /** 経費論理削除 */
  deleteExpense: (id: number) =>
    apiFetch<MessageResponse>(`/api/v1/expenses/${id}`, {
      method: "DELETE",
    }),

  /** 減価償却スケジュール取得 */
  depreciation: (propertyId?: number) => {
    const query = propertyId ? `?property_id=${propertyId}` : "";
    return apiFetch<DepreciationDetailResponse>(
      `/api/v1/finance/depreciation${query}`,
      { cache: "no-store" }
    );
  },

  /** 減価償却自動計上 */
  autoBookDepreciation: (payload: AutoBookDepreciationRequest) =>
    apiFetch<AutoBookDepreciationResponse>(
      "/api/v1/finance/depreciation/auto-book",
      { method: "POST", body: payload }
    ),

  /** 確定申告 CSV 出力 URL */
  csvExportUrl: (year: number) => `/api/v1/finance/export/csv?year=${year}`,
};

// ============================================================
//  システム API
// ============================================================
export const systemApi = {
  /** システム設定取得 */
  settings: () =>
    apiFetch<SystemConfigsResponse>("/api/v1/system/settings", {
      cache: "no-store",
    }),

  /** システム設定更新 */
  updateSettings: (payload: SystemConfigUpdate) =>
    apiFetch<MessageResponse>("/api/v1/system/settings", {
      method: "POST",
      body: payload,
    }),

  /** 監査ログ取得 */
  auditLogs: (params?: {
    entity_type?: string;
    action_type?: string;
    from_date?: string;
    to_date?: string;
    page?: number;
    per_page?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.entity_type) qs.set("entity_type", params.entity_type);
    if (params?.action_type) qs.set("action_type", params.action_type);
    if (params?.from_date) qs.set("from_date", params.from_date);
    if (params?.to_date) qs.set("to_date", params.to_date);
    if (params?.page) qs.set("page", String(params.page));
    if (params?.per_page) qs.set("per_page", String(params.per_page));
    const query = qs.toString() ? `?${qs}` : "";
    return apiFetch<AuditLogListResponse>(`/api/v1/system/audit-log${query}`, {
      cache: "no-store",
    });
  },
};

// ============================================================
//  ユーティリティ
// ============================================================

/** 日本円フォーマット */
export function formatCurrency(amount: number | null | undefined): string {
  if (amount === null || amount === undefined) return "—";
  return new Intl.NumberFormat("ja-JP", {
    style: "currency",
    currency: "JPY",
  }).format(amount);
}

/** 日付フォーマット (YYYY-MM-DD → YYYY年M月D日) */
export function formatDate(dateStr: string | null | undefined): string {
  if (!dateStr) return "—";
  const [year, month, day] = dateStr.split("-");
  return `${year}年${parseInt(month)}月${parseInt(day)}日`;
}

/** 年月フォーマット */
export function formatYearMonth(year: number, month: number): string {
  return `${year}年${month}月`;
}

/** 稼働率の色クラス */
export function occupancyRateColor(rate: number): string {
  if (rate >= 90) return "text-green-600";
  if (rate >= 70) return "text-yellow-600";
  return "text-red-600";
}

/** ステータスラベル */
export const STATUS_LABELS = {
  room: {
    vacant: "空室",
    occupied: "入居中",
    partial: "一部入居",
    maintenance: "メンテナンス",
  },
  billing: {
    paid: "入金済",
    partial: "一部入金",
    unpaid: "未入金",
  },
  tenant: {
    active: "入居中",
    moved_out: "退去済",
  },
  property: {
    owned: "購入物件",
    leased: "賃貸（転貸）",
  },
  gender: {
    male: "男性",
    female: "女性",
    other: "その他",
  },
  payment_method: {
    transfer: "振込",
    cash: "現金",
    other: "その他",
  },
  room_type: {
    private: "個室",
    dormitory: "ドミトリー",
  },
} as const;
