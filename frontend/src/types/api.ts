export type UserRole =
  | "teamsource_admin"
  | "org_admin"
  | "hse_manager"
  | "hse_officer"
  | "supervisor"
  | "employee";

export interface Organisation {
  id: string;
  name: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Site {
  id: string;
  organisation_id: string;
  name: string;
  location: string | null;
  created_at: string;
  updated_at: string;
}

export interface User {
  id: string;
  organisation_id: string;
  site_id: string | null;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: User;
  organisation: Organisation;
}

export interface MeResponse {
  user: User;
  organisation: Organisation;
  site: Site | null;
}

export type IncidentType =
  | "injury"
  | "near_miss"
  | "property_damage"
  | "environmental_incident"
  | "unsafe_act"
  | "unsafe_condition"
  | "fire_or_explosion"
  | "equipment_failure"
  | "other";

export type IncidentSeverity = "low" | "medium" | "high" | "critical";
export type IncidentStatus = "reported" | "under_investigation" | "resolved" | "closed";

export interface Incident {
  id: string;
  organisation_id: string;
  site_id: string | null;
  reported_by: string | null;
  title: string;
  description: string;
  location: string;
  incident_type: IncidentType;
  severity: IncidentSeverity;
  incident_datetime: string;
  status: IncidentStatus;
  created_at: string;
  updated_at: string;
}

export type HazardCategory =
  | "physical"
  | "chemical"
  | "biological"
  | "ergonomic"
  | "psychosocial"
  | "electrical"
  | "mechanical"
  | "fire"
  | "environmental"
  | "working_at_height"
  | "other";

export type RiskRating = "low" | "medium" | "high" | "critical";
export type HazardStatus = "open" | "assessed" | "mitigating" | "controlled" | "closed";

export interface Hazard {
  id: string;
  organisation_id: string;
  site_id: string | null;
  reported_by: string | null;
  assigned_to: string | null;
  title: string;
  description: string;
  location: string;
  category: HazardCategory;
  likelihood: number;
  severity: number;
  risk_score: number;
  risk_rating: RiskRating;
  existing_controls: string | null;
  recommended_mitigation: string | null;
  residual_likelihood: number | null;
  residual_severity: number | null;
  residual_risk_score: number | null;
  residual_risk_rating: RiskRating | null;
  review_date: string | null;
  status: HazardStatus;
  created_at: string;
  updated_at: string;
}

export interface RiskMatrixCell {
  likelihood: number;
  severity: number;
  score: number;
  rating: RiskRating;
  count: number;
}

export interface RiskMatrixResponse {
  cells: RiskMatrixCell[];
  total_hazards: number;
}

export type InspectionType =
  | "routine"
  | "audit"
  | "equipment"
  | "environmental"
  | "fire_safety"
  | "ppe"
  | "compliance"
  | "follow_up"
  | "other";

export type InspectionStatus = "scheduled" | "in_progress" | "completed" | "cancelled";
export type ChecklistResult = "pending" | "pass" | "fail" | "na";

export interface InspectionItem {
  id: string;
  organisation_id: string;
  inspection_id: string;
  category: string | null;
  question: string;
  result: ChecklistResult;
  is_non_conformity: boolean;
  severity: IncidentSeverity | null;
  notes: string | null;
  order_index: number;
  created_at: string;
  updated_at: string;
}

export interface Inspection {
  id: string;
  organisation_id: string;
  site_id: string | null;
  inspector_id: string | null;
  created_by: string | null;
  title: string;
  description: string | null;
  inspection_type: InspectionType;
  scheduled_date: string;
  completed_date: string | null;
  status: InspectionStatus;
  overall_score: number | string | null;
  findings_summary: string | null;
  items: InspectionItem[];
  created_at: string;
  updated_at: string;
}

export type CapaActionType = "corrective" | "preventive";
export type CapaStatus =
  | "open"
  | "in_progress"
  | "pending_verification"
  | "closed"
  | "cancelled";

export interface CapaAction {
  id: string;
  organisation_id: string;
  site_id: string | null;
  incident_id: string | null;
  hazard_id: string | null;
  inspection_id: string | null;
  inspection_item_id: string | null;
  assigned_to: string | null;
  created_by: string | null;
  verified_by: string | null;
  title: string;
  description: string;
  action_type: CapaActionType;
  priority: IncidentSeverity;
  status: CapaStatus;
  due_date: string;
  progress_percent: number;
  closure_notes: string | null;
  closure_evidence: string | null;
  completed_at: string | null;
  verified_at: string | null;
  is_overdue: boolean;
  created_at: string;
  updated_at: string;
}

export interface Notification {
  id: string;
  organisation_id: string;
  user_id: string;
  title: string;
  message: string;
  notification_type: string;
  severity: "info" | "warning" | "critical";
  entity_type: string | null;
  entity_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface ListResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface CapaListResponse extends ListResponse<CapaAction> {
  overdue_count: number;
}

export interface NotificationListResponse extends ListResponse<Notification> {
  unread_count: number;
}

export interface CountBucket {
  key: string;
  count: number;
}

export interface MonthlyTrendPoint {
  month: string;
  incidents: number;
  hazards: number;
  inspections: number;
}

export interface SitePerformanceRow {
  site_id: string | null;
  site_name: string;
  total_incidents: number;
  open_incidents: number;
  high_risk_hazards: number;
  completed_inspections: number;
  overdue_capas: number;
}

export interface DashboardOverview {
  total_incidents: number;
  open_incidents: number;
  critical_high_incidents: number;
  total_hazards: number;
  high_critical_hazards: number;
  total_inspections: number;
  completed_inspections: number;
  average_inspection_score: number | null;
  non_conformities: number;
  total_capas: number;
  open_capas: number;
  overdue_capas: number;
  closed_capas: number;
  capa_closure_rate: number;
}

export interface DashboardResponse {
  overview: DashboardOverview;
  incidents_by_severity: CountBucket[];
  incidents_by_status: CountBucket[];
  incidents_by_type: CountBucket[];
  hazards_by_risk_rating: CountBucket[];
  hazards_by_category: CountBucket[];
  inspections_by_status: CountBucket[];
  capas_by_status: CountBucket[];
  capas_by_priority: CountBucket[];
  monthly_trend: MonthlyTrendPoint[];
  site_performance: SitePerformanceRow[];
}

export interface SummaryReportResponse {
  generated_at: string;
  date_from: string | null;
  date_to: string | null;
  site_id: string | null;
  organisation_name: string;
  overview: DashboardOverview;
  incidents_by_severity: CountBucket[];
  hazards_by_risk_rating: CountBucket[];
  capas_by_status: CountBucket[];
  site_performance: SitePerformanceRow[];
}
