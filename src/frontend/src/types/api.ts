/**
 * api.ts — バックエンド OpenAPI スキーマから導出した TypeScript 型定義
 *
 * バックエンド schemas.py (Pydantic v2) の定義と対応している。
 * 金額は number（円単位整数）、日付は string (YYYY-MM-DD)。
 */

// ============================================================
//  共通エラー
// ============================================================
export interface ApiError {
  detail: string | { loc: string[]; msg: string; type: string }[];
}

export interface MessageResponse {
  message: string;
}

// ============================================================
//  認証
// ============================================================
export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  message: string;
  username: string;
  access_token?: string;
  token_type?: string;
}

export interface PasswordChangeRequest {
  current_password: string;
  new_password: string;
  new_password_confirm: string;
}

// ============================================================
//  物件 (Property)
// ============================================================
export type PropertyType = "owned" | "leased";
export type StructureType =
  | "wood"
  | "light_steel"
  | "light_steel_s"
  | "light_steel_m"
  | "steel"
  | "rc"
  | "src";

export interface PropertyResponse {
  id: number;
  name: string;
  address: string;
  property_type: PropertyType;
  structure: StructureType | string | null;
  built_year: number | null;
  total_floor_area: number | null;
  // owned 物件
  purchase_price: number | null;
  land_price: number | null;
  building_price: number | null;
  purchase_date: string | null; // YYYY-MM-DD
  useful_life_years: number | null;
  // leased 物件
  lease_monthly_cost: number | null;
  lease_start_date: string | null;
  lease_end_date: string | null;
  // 共通
  property_tax_annual: number | null;
  fixed_asset_tax_annual: number | null;
  monthly_rent_cost: number | null;
  memo: string | null;
  is_active: boolean;
  total_rooms: number | null;
  occupied_rooms: number | null;
  occupancy_rate: number | null;
  monthly_income: number | null;
  created_at: string; // ISO datetime
  updated_at: string;
}

export interface PropertyCreate {
  name: string;
  address: string;
  property_type: PropertyType;
  structure?: StructureType | string | null;
  built_year?: number | null;
  total_floor_area?: number | null;
  // owned
  purchase_price?: number | null;
  land_price?: number | null;
  building_price?: number | null;
  purchase_date?: string | null;
  useful_life_years?: number | null;
  // leased
  lease_monthly_cost?: number | null;
  lease_start_date?: string | null;
  lease_end_date?: string | null;
  // 共通
  property_tax_annual?: number | null;
  fixed_asset_tax_annual?: number | null;
  memo?: string | null;
}

export type PropertyUpdate = Partial<PropertyCreate> & {
  is_active?: boolean;
};

export interface PropertyListItem {
  id: number;
  name: string;
  address: string;
  property_type: PropertyType;
  is_active: boolean;
  total_rooms: number;
  occupied_rooms: number;
  occupancy_rate: number;
  monthly_income: number;
}

export interface PropertyListResponse {
  properties: PropertyResponse[];
  total: number;
}

export interface OccupancySummary {
  total_rooms: number;
  occupied_rooms: number;
  vacant_rooms: number;
  occupancy_rate: number;
  total_beds: number;
  occupied_beds: number;
  bed_occupancy_rate: number;
}

export interface PropertyDetailResponse extends PropertyResponse {
  rooms: RoomListItem[];
  occupancy_summary: OccupancySummary;
}

// ============================================================
//  部屋 (Room)
// ============================================================
export type RoomStatus = "vacant" | "occupied" | "maintenance" | "partial";
export type RoomType = "private" | "dormitory";

export interface RoomResponse {
  id: number;
  property_id: number;
  room_number: string;
  room_name: string | null;
  room_type: RoomType;
  bed_count: number | null;
  capacity: number | null;
  floor_area: number | null;
  standard_rent: number;
  status: RoomStatus;
  memo: string | null;
  is_active: boolean;
  current_tenant_name: string | null;
  occupied_bed_count: number | null;
  created_at: string;
  updated_at: string;
}

export interface RoomCreate {
  property_id: number;
  room_number: string;
  room_name?: string | null;
  room_type?: RoomType;
  bed_count?: number | null;
  capacity?: number | null;
  floor_area?: number | null;
  standard_rent: number;
  memo?: string | null;
}

export interface RoomUpdate {
  room_number?: string | null;
  room_name?: string | null;
  room_type?: RoomType | null;
  bed_count?: number | null;
  capacity?: number | null;
  floor_area?: number | null;
  standard_rent?: number | null;
  status?: RoomStatus | null;
  memo?: string | null;
  is_active?: boolean;
}

export interface RoomListItem {
  id: number;
  property_id: number;
  room_number: string;
  room_name: string | null;
  room_type: RoomType;
  bed_count: number | null;
  capacity: number | null;
  floor_area: number | null;
  standard_rent: number;
  status: RoomStatus;
  is_active: boolean;
  current_tenant_name: string | null;
  floor_area_sqm?: number | null;
  occupied_bed_count?: number | null;
}

export interface RoomDetailResponse {
  id: number;
  property_id: number;
  room_number: string;
  room_name: string | null;
  room_type: RoomType;
  bed_count: number | null;
  capacity: number | null;
  floor_area: number | null;
  standard_rent: number;
  status: RoomStatus;
  memo: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  property: PropertyResponse;
  dormitory_beds: DormitoryBedResponse[];
  active_leases: LeaseResponse[];
}

// ============================================================
//  ドミトリーベッド (DormitoryBed)
// ============================================================
export type BedStatus = "vacant" | "occupied" | "maintenance";

export interface DormitoryBedResponse {
  id: number;
  room_id: number;
  bed_number: string;
  status: BedStatus;
  memo: string | null;
  current_tenant_name: string | null;
  current_tenant_id: number | null;
  monthly_rent: number | null;
  created_at: string;
  updated_at: string;
}

// ============================================================
//  住人 (Tenant)
// ============================================================
export type TenantStatus = "active" | "moved_out";
export type GenderType = "male" | "female" | "other";

export interface TenantResponse {
  id: number;
  full_name: string;
  full_name_kana: string | null;
  birth_date: string | null; // YYYY-MM-DD
  gender: GenderType | null;
  nationality: string;
  // PII マスキング済み
  phone: string | null;
  phone_masked?: string | null;
  email: string | null;
  emergency_contact_name: string | null;
  emergency_contact_relation: string | null;
  emergency_contact_phone: string | null;
  emergency_contact_phone_masked?: string | null;
  occupation: string | null;
  is_active: boolean;
  status: string;
  memo: string | null;
  created_at: string;
  updated_at: string;
  // 付加情報
  current_room_number?: string | null;
  current_property_name?: string | null;
  move_in_date?: string | null;
}

export interface TenantCreate {
  full_name: string;
  full_name_kana?: string | null;
  birth_date?: string | null;
  gender?: GenderType | null;
  nationality?: string;
  phone?: string | null;
  email?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_relation?: string | null;
  emergency_contact_phone?: string | null;
  occupation?: string | null;
  memo?: string | null;
  // 入居手続き
  room_id: number;
  bed_id?: number | null;
  move_in_date: string;
  monthly_rent: number;
  deposit?: number;
  key_money?: number;
  contract_type?: "ordinary" | "fixed_term";
  contract_years?: number | null;
}

export interface TenantUpdate {
  full_name?: string | null;
  full_name_kana?: string | null;
  birth_date?: string | null;
  gender?: GenderType | null;
  nationality?: string | null;
  phone?: string | null;
  email?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_relation?: string | null;
  emergency_contact_phone?: string | null;
  occupation?: string | null;
  memo?: string | null;
}

export interface TenantListItem {
  id: number;
  full_name: string;
  full_name_kana: string | null;
  status: TenantStatus | string;
  is_active: boolean;
  current_room_number?: string | null;
  current_property_name?: string | null;
  room_number?: string | null;
  property_name?: string | null;
  move_in_date: string | null;
  monthly_rent: number | null;
  rent_status: string | null;
  overdue_months: number;
  email?: string | null;
}

export interface TenantListResponse {
  tenants: TenantListItem[];
  total: number;
  page?: number;
  per_page?: number;
}

export interface TenantDetailResponse {
  tenant: TenantResponse;
  current_lease: LeaseResponse | null;
  current_room: RoomResponse | null;
  current_property: PropertyResponse | null;
  current_bed: DormitoryBedResponse | null;
  lease_history: LeaseResponse[];
}

export interface MoveOutRequest {
  move_out_date: string;
  deposit_returned?: number;
  deposit_deduction?: number;
  deposit_deduction_reason?: string | null;
  memo?: string | null;
}

// ============================================================
//  リース（入居契約）
// ============================================================
export type ContractType = "ordinary" | "fixed_term";

export interface LeaseResponse {
  id: number;
  tenant_id: number;
  room_id: number;
  bed_id: number | null;
  bed_number: string | null;
  move_in_date: string;
  move_out_date: string | null;
  monthly_rent: number;
  deposit: number;
  key_money: number;
  deposit_returned: number | null;
  deposit_deduction: number | null;
  deposit_deduction_reason: string | null;
  contract_type: ContractType;
  contract_years: number | null;
  is_active: boolean;
  memo: string | null;
  created_at: string;
  updated_at: string;
  // 付加情報
  tenant_name?: string | null;
  room_number?: string | null;
  property_name?: string | null;
}

export interface LeaseUpdateRequest {
  monthly_rent?: number | null;
  memo?: string | null;
}

export interface LeaseHistoryItem {
  lease: LeaseResponse;
  tenant_name: string;
  tenant_id: number;
}

// ============================================================
//  家賃請求・入金 (RentBilling / RentPayment)
// ============================================================
export type BillingStatus = "unpaid" | "partial" | "paid";
export type PaymentMethod = "transfer" | "cash" | "other";

export interface RentBillingResponse {
  id: number;
  lease_id: number;
  billing_year: number;
  billing_month: number;
  billing_amount: number;
  is_prorated: boolean;
  prorate_days: number | null;
  due_date: string;
  status: BillingStatus;
  paid_amount: number;
  unpaid_amount?: number;
  created_at: string;
  updated_at: string;
  // 付加情報
  tenant_name?: string | null;
  room_number?: string | null;
  property_name?: string | null;
  is_overdue?: boolean;
}

export interface RentPaymentCreate {
  billing_id?: number;
  payment_date: string;
  amount: number;
  payment_method: PaymentMethod;
  transfer_name?: string | null;
  memo?: string | null;
}

export interface RentPaymentResponse {
  id: number;
  billing_id: number;
  payment_date: string;
  amount: number;
  payment_method: PaymentMethod | string;
  transfer_name: string | null;
  memo: string | null;
  is_cancelled: boolean;
  created_at: string;
}

export interface BillingDetailItem {
  billing_id: number;
  lease_id?: number;
  tenant_name: string;
  tenant_id?: number;
  room_number: string;
  property_name: string;
  billing_amount: number;
  paid_amount: number;
  remaining: number;
  status: BillingStatus;
  due_date: string;
  is_overdue: boolean;
  overdue_days: number;
  is_prorated: boolean;
  payments: RentPaymentResponse[];
}

export interface RentSummary {
  total_billing: number;
  total_paid: number;
  paid_count: number;
  unpaid_count: number;
  partial_count: number;
}

export interface RentBillingListResponse {
  year: number;
  month: number;
  billings: BillingDetailItem[];
  summary: RentSummary;
}

export interface GenerateBillingRequest {
  year: number;
  month: number;
}

export interface GenerateBillingResponse {
  generated_count: number;
  skipped_count: number;
  message: string;
}

export interface UnpaidAlertResponse {
  billing_id: number;
  lease_id: number;
  tenant_id: number;
  tenant_name: string;
  room_number: string;
  property_name: string;
  billing_year: number;
  billing_month: number;
  billing_amount: number;
  paid_amount: number;
  unpaid_amount: number;
  due_date: string;
  overdue_days: number;
  status: string;
}

// ============================================================
//  経費 (Expense)
// ============================================================
export type ExpenseCategory =
  | "depreciation"
  | "repair"
  | "management_fee"
  | "insurance"
  | "property_tax"
  | "utilities"
  | "advertising"
  | "loan_interest"
  | "lease_cost"
  | "consumables"
  | "misc";

export const EXPENSE_CATEGORY_LABELS: Record<ExpenseCategory, string> = {
  depreciation: "減価償却費",
  repair: "修繕費",
  management_fee: "管理費",
  insurance: "損害保険料",
  property_tax: "租税公課（固定資産税）",
  utilities: "水道光熱費",
  advertising: "広告宣伝費",
  loan_interest: "借入金利子",
  lease_cost: "地代家賃（支払家賃）",
  consumables: "消耗品費",
  misc: "雑費",
};

export interface ExpenseCreate {
  property_id?: number | null;
  expense_date: string;
  category: ExpenseCategory;
  amount: number;
  description?: string | null;
  fiscal_year?: number | null;
  utility_type?: string | null;
}

export interface ExpenseUpdate {
  property_id?: number | null;
  expense_date?: string | null;
  category?: ExpenseCategory | null;
  amount?: number | null;
  description?: string | null;
  fiscal_year?: number | null;
  utility_type?: string | null;
}

export interface ExpenseResponse {
  id: number;
  property_id: number | null;
  expense_date: string;
  category: ExpenseCategory;
  category_label: string;
  amount: number;
  description: string | null;
  is_depreciation: boolean;
  fiscal_year: number;
  utility_type: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  // 付加情報
  property_name?: string | null;
}

// ============================================================
//  減価償却 (DepreciationSchedule)
// ============================================================
export interface DepreciationScheduleResponse {
  id: number;
  property_id: number;
  fiscal_year: number;
  depreciation_amount: number;
  book_value_start: number;
  book_value_end: number;
  is_final_year: boolean;
  is_booked: boolean;
  created_at: string;
}

export interface DepreciationCalculationBasis {
  depreciable_cost: number;
  rate: number;
  annual_amount: number;
  remaining_years: number;
}

export interface DepreciationDetailResponse {
  property: PropertyResponse;
  schedule: DepreciationScheduleResponse[];
  calculation_basis: DepreciationCalculationBasis | null;
  current_book_value: number | null;
}

export interface AutoBookDepreciationRequest {
  fiscal_year: number;
}

export interface AutoBookDepreciationResponse {
  booked_count: number;
  skipped_count: number;
  message: string;
}

export interface UsefulLifeResponse {
  structure: string;
  useful_life_years: number;
  depreciation_rate: number;
}

// ============================================================
//  財務サマリー (FinanceSummary)
// ============================================================
export interface MonthlySummaryItem {
  month: number;
  rent_income: number;
  expense_total: number;
  depreciation: number;
  profit: number;
}

export interface AnnualSummary {
  total_rent_income: number;
  total_expense: number;
  total_depreciation: number;
  real_estate_income: number;
}

export interface ExpenseByCategory {
  depreciation: number;
  repair: number;
  management_fee: number;
  insurance: number;
  property_tax: number;
  utilities: number;
  advertising: number;
  loan_interest: number;
  lease_cost: number;
  consumables: number;
  misc: number;
}

export interface PropertyBreakdownItem {
  property_id: number;
  property_name: string;
  rent_income: number;
  expense: number;
  profit: number;
}

export interface FinanceSummaryResponse {
  year: number;
  monthly_summary: MonthlySummaryItem[];
  annual_summary: AnnualSummary;
  expense_by_category: ExpenseByCategory;
  property_breakdown: PropertyBreakdownItem[];
}

// ============================================================
//  ダッシュボード
// ============================================================
export interface OccupancySummaryDashboard {
  total_rooms: number;
  occupied_rooms: number;
  vacant_rooms: number;
  occupancy_rate: number;
  // ドミトリー対応
  total_beds?: number;
  occupied_beds?: number;
  bed_occupancy_rate?: number;
}

export interface RentMonthlySummary {
  year: number;
  month: number;
  total_count: number;
  paid_count: number;
  unpaid_count: number;
  partial_count: number;
  total_billing: number;
  total_paid: number;
  total_unpaid: number;
}

export interface OverdueBillingItem {
  billing_id: number;
  tenant_name: string;
  room_number: string;
  property_name: string;
  billing_month: string;
  billing_amount: number;
  paid_amount: number;
  overdue_months: number;
  due_date: string;
}

export interface MonthlyTrendItem {
  year: number;
  month: number;
  income: number;
  expense: number;
  profit: number;
}

export interface DashboardResponse {
  occupancy: OccupancySummaryDashboard;
  rent_summary: RentMonthlySummary;
  overdue_billings: OverdueBillingItem[];
  monthly_trends: MonthlyTrendItem[];
}

// ============================================================
//  システム設定・監査ログ
// ============================================================
export interface SystemConfigItem {
  key: string;
  value: string;
  description: string | null;
}

export interface SystemConfigsResponse {
  configs: Record<string, string | number | boolean | null>;
  last_backup_at: string | null;
  db_file_size_mb: number;
  audit_log_count: number;
}

export interface SystemConfigUpdate {
  rent_due_day?: number;
  alert_overdue_days?: number;
  session_timeout_minutes?: number;
  backup_reminder_days?: number;
  fiscal_year_start_month?: number;
  [key: string]: string | number | boolean | null | undefined;
}

export interface AuditLogResponse {
  id: number;
  action_type: string;
  entity_type: string;
  entity_id: number | null;
  changed_fields: string | null;
  old_values: string | null;
  new_values: string | null;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogListResponse {
  logs: AuditLogResponse[];
  total: number;
  page: number;
  per_page: number;
}

// ============================================================
//  住人別入金履歴
// ============================================================
export interface BillingHistoryItem {
  year: number;
  month: number;
  billing_amount: number;
  paid_amount: number;
  status: BillingStatus;
  payments: RentPaymentResponse[];
}

export interface TenantPaymentHistoryResponse {
  tenant: TenantResponse;
  billing_history: BillingHistoryItem[];
  total_paid: number;
  overdue_count: number;
}

// ============================================================
//  API エンドポイント専用
// ============================================================
export interface VacantRoomItem {
  id: number;
  room_number: string;
  room_type: RoomType;
  property_name: string;
  property_id: number;
  standard_rent: number;
  status: RoomStatus;
  bed_count: number | null;
  capacity: number | null;
}

export interface MonthlyTrendResponse {
  labels: string[];
  income: number[];
  expense: number[];
  profit: number[];
}
