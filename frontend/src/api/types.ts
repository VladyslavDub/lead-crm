export interface User {
  id: number
  email: string
  first_name: string
  last_name: string
  display_name: string
  role: 'admin' | 'manager'
  is_admin: boolean
}

export interface Stage {
  id: number
  name: string
  slug: string
  order: number
  is_won: boolean
  is_lost: boolean
}

export interface Source {
  id: number
  name: string
  slug: string
}

export interface Lead {
  id: number
  name: string
  email: string
  phone: string
  company: string
  stage: string
  stage_name: string
  source: string | null
  source_name: string | null
  owner: number | null
  owner_name: string | null
  notes: string
  next_contact_at: string | null
  created_at: string
  updated_at: string
}

export type ActivityType =
  | 'created'
  | 'updated'
  | 'stage_changed'
  | 'note'
  | 'assigned'
  | 'follow_up'
  | 'notification'
  | 'duplicate'

export interface Activity {
  id: number
  type: ActivityType
  message: string
  meta: Record<string, unknown>
  actor_name: string | null
  created_at: string
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface Dashboard {
  totals: {
    all: number
    new_this_week: number
    in_progress: number
    won: number
    lost: number
    conversion_rate: number
    needs_attention: number
    failed_tasks: number
  }
  by_stage: { slug: string; name: string; count: number; order: number }[]
  by_source: { slug: string; name: string; count: number }[]
  needs_attention: Lead[]
  recent_activity: (Activity & { lead_id: number; lead_name: string })[]
}

export interface PipelineColumn {
  stage: Stage
  count: number
  leads: Lead[]
}

export type ImportRowStatus = 'new' | 'duplicate_existing' | 'duplicate_in_file' | 'error'

export interface ImportRow {
  row: number
  status: ImportRowStatus
  errors: string[]
  data: { name: string; email: string; phone: string; company: string; notes: string }
  existing_lead_id?: number
  existing_lead_name?: string
  first_row?: number
}

export interface LeadImport {
  id: number
  file_name: string
  source: string | null
  status: 'preview' | 'processing' | 'completed' | 'failed'
  uploaded_by_name: string | null
  total_rows: number
  new_count: number
  duplicate_count: number
  error_count: number
  created_count: number
  skipped_count: number
  error: string
  created_at: string
  finished_at: string | null
  rows?: ImportRow[]
}

export interface TaskLog {
  id: number
  kind: 'notify_email' | 'csv_import'
  kind_display: string
  status: 'pending' | 'running' | 'retrying' | 'success' | 'failed'
  lead: number | null
  lead_name: string | null
  rule_name: string | null
  payload: Record<string, unknown>
  attempts: number
  max_attempts: number
  error: string
  result: string
  created_at: string
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
}

export interface AutomationRule {
  id: number
  name: string
  trigger: 'lead_created' | 'stage_changed'
  trigger_display: string
  action: 'send_email' | 'set_follow_up'
  action_display: string
  source: string | null
  stage: string | null
  recipients: string
  follow_up_days: number
  is_active: boolean
}

export interface WebhookEvent {
  id: number
  provider: string
  idempotency_key: string | null
  status: 'processed' | 'rejected' | 'failed'
  error: string
  response_status: number
  response_body: Record<string, unknown>
  payload: Record<string, unknown> | null
  lead: number | null
  lead_name: string | null
  is_duplicate_lead: boolean
  created_at: string
}

export interface SampleWebhookResult {
  mode: 'new' | 'replay' | 'duplicate'
  request: { headers: Record<string, string>; body: Record<string, string> }
  response: { status: number; body: Record<string, unknown>; headers: Record<string, string> }
}
