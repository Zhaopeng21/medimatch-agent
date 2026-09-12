export type User = {
  id: string;
  email: string;
  display_name: string | null;
  role: 'user' | 'admin';
  is_active: boolean;
  created_at: string;
};

type RegisterInput = {
  email: string;
  password: string;
  display_name?: string;
};

type LoginInput = {
  email: string;
  password: string;
};

type TokenResponse = {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
};

const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:8000';

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly requestId: string | null = null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set('Content-Type', 'application/json');

  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      detail?: string;
      request_id?: string;
    } | null;
    throw new ApiError(
      typeof body?.detail === 'string' ? body.detail : 'Please check your request and try again.',
      response.status,
      response.headers.get('X-Request-ID') ?? body?.request_id ?? null,
    );
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function registerUser(input: RegisterInput): Promise<User> {
  return request<User>('/api/v1/users/register', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export function loginUser(input: LoginInput): Promise<TokenResponse> {
  return request<TokenResponse>('/api/v1/users/login', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export function getCurrentUser(token: string): Promise<User> {
  return request<User>('/api/v1/users/me', {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}

export type PatientContext = {
  primary_symptom: string | null;
  duration: string | null;
  severity: string | null;
  location: string | null;
  red_flags: string[];
};

export type ChatResponse = {
  session_id: string;
  message_id: string | null;
  assistant_message: string;
  triage_status: 'INQUIRING' | 'MINOR' | 'MODERATE' | 'URGENT' | null;
  tool_intent: string | null;
  patient_context: PatientContext;
};

export function sendChatMessage(
  token: string,
  message: string,
  sessionId: string | null,
  messageId: string,
  signal: AbortSignal,
): Promise<ChatResponse> {
  return request<ChatResponse>('/api/v1/chat', {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ message, session_id: sessionId, message_id: messageId }),
    cache: 'no-store',
    signal,
  });
}

export function updateUserProfile(token: string, displayName: string | null): Promise<User> {
  return request<User>('/api/v1/users/me', {
    method: 'PATCH',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ display_name: displayName }),
  });
}

export function changeUserPassword(token: string, currentPassword: string, newPassword: string): Promise<void> {
  return request<void>('/api/v1/users/me/password', {
    method: 'PUT',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  });
}

export function deactivateUserAccount(token: string, password: string): Promise<void> {
  return request<void>('/api/v1/users/me', {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ password }),
  });
}

export function clearChat(token: string, sessionId: string): Promise<void> {
  return request<void>(`/api/v1/chat/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
    keepalive: true,
  });
}

export type MedicineCatalogItem = {
  active_ingredient: string;
  nz_classification: string;
  classification_conditions: string[];
  product_examples: string[];
  formulations: string[];
  source_urls: string[];
  last_verified: string;
};

export type MedicineCatalogResponse = {
  items: MedicineCatalogItem[];
  total: number;
  offset: number;
  limit: number;
  query: string | null;
  evidence_notice: string;
};

export function getMedicines(
  token: string,
  query = '',
  signal?: AbortSignal,
): Promise<MedicineCatalogResponse> {
  const params = new URLSearchParams({ limit: '50' });
  if (query.trim()) params.set('q', query.trim());
  return request<MedicineCatalogResponse>(`/api/v1/medicines?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export type Favourite = {
  id: string;
  medicine: MedicineCatalogItem;
  created_at: string;
};

export type FavouriteListResponse = {
  items: Favourite[];
  total: number;
  offset: number;
  limit: number;
  query: string | null;
};

export function getFavourites(token: string, query = '', signal?: AbortSignal): Promise<FavouriteListResponse> {
  const params = new URLSearchParams({ limit: '100' });
  if (query.trim()) params.set('q', query.trim());
  return request<FavouriteListResponse>(`/api/v1/favourites?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export function addFavourite(token: string, activeIngredient: string): Promise<Favourite> {
  return request<Favourite>('/api/v1/favourites', {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ active_ingredient: activeIngredient }),
  });
}

export function deleteFavourite(token: string, favouriteId: string): Promise<void> {
  return request<void>(`/api/v1/favourites/${encodeURIComponent(favouriteId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
}

export type FeedbackCategory = 'general' | 'medicine_data' | 'ai_response' | 'map_result' | 'technical';
export type FeedbackStatus = 'pending' | 'in_progress' | 'resolved';

export type UserFeedback = {
  id: string;
  category: FeedbackCategory;
  message: string;
  status: FeedbackStatus;
  admin_response: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
};

export type FeedbackListResponse = {
  items: UserFeedback[];
  total: number;
};

export function getOwnFeedback(token: string, signal?: AbortSignal): Promise<FeedbackListResponse> {
  return request<FeedbackListResponse>('/api/v1/feedback/me', {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export function submitUserFeedback(token: string, category: FeedbackCategory, message: string): Promise<UserFeedback> {
  return request<UserFeedback>('/api/v1/feedback', {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ category, message }),
  });
}

export function updateUserFeedback(token: string, feedbackId: string, category: FeedbackCategory, message: string): Promise<UserFeedback> {
  return request<UserFeedback>(`/api/v1/feedback/${encodeURIComponent(feedbackId)}`, {
    method: 'PUT',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ category, message }),
  });
}

export function deleteUserFeedback(token: string, feedbackId: string): Promise<void> {
  return request<void>(`/api/v1/feedback/${encodeURIComponent(feedbackId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
}

export type AdminDashboardSummary = {
  total_users: number;
  active_users: number;
  inactive_users: number;
  admin_users: number;
  published_medicine_records: number;
  pending_feedback: number;
  in_progress_feedback: number;
  resolved_feedback: number;
  rag_management_enabled: false;
};

export type AdminFeedback = {
  id: string;
  category: FeedbackCategory;
  message: string;
  status: FeedbackStatus;
  admin_response: string | null;
  handled_by_user_id: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  submitter: {
    id: string;
    email: string;
    display_name: string | null;
  };
};

export type AdminFeedbackListResponse = {
  items: AdminFeedback[];
  total: number;
  offset: number;
  limit: number;
  query: string | null;
  status: FeedbackStatus | null;
  category: FeedbackCategory | null;
};

export type AdminUserListResponse = {
  items: User[];
  total: number;
  offset: number;
  limit: number;
  query: string | null;
};

export type AdminAuditLog = {
  id: string;
  actor_user_id: string | null;
  target_user_id: string | null;
  action: string;
  details: Record<string, unknown>;
  created_at: string;
};

export function getAdminDashboard(token: string, signal?: AbortSignal): Promise<AdminDashboardSummary> {
  return request<AdminDashboardSummary>('/api/v1/admin/dashboard', {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export function getAdminUsers(token: string, query = '', signal?: AbortSignal): Promise<AdminUserListResponse> {
  const params = new URLSearchParams({ limit: '100' });
  if (query.trim()) params.set('q', query.trim());
  return request<AdminUserListResponse>(`/api/v1/admin/users?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export function updateAdminUserStatus(token: string, userId: string, isActive: boolean): Promise<User> {
  return request<User>(`/api/v1/admin/users/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ is_active: isActive }),
  });
}

export function getAdminAuditLogs(token: string, signal?: AbortSignal): Promise<AdminAuditLog[]> {
  return request<AdminAuditLog[]>('/api/v1/admin/audit-logs?limit=20', {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export function getAdminFeedback(
  token: string,
  filters: {
    query?: string;
    status?: FeedbackStatus | '';
    category?: FeedbackCategory | '';
    offset?: number;
    limit?: number;
  },
  signal?: AbortSignal,
): Promise<AdminFeedbackListResponse> {
  const params = new URLSearchParams({
    offset: String(filters.offset ?? 0),
    limit: String(filters.limit ?? 20),
  });
  if (filters.query?.trim()) params.set('q', filters.query.trim());
  if (filters.status) params.set('status', filters.status);
  if (filters.category) params.set('category', filters.category);
  return request<AdminFeedbackListResponse>(`/api/v1/admin/feedback?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  });
}

export function updateAdminFeedback(
  token: string,
  feedbackId: string,
  nextStatus: FeedbackStatus,
  adminResponse: string | null,
): Promise<AdminFeedback> {
  return request<AdminFeedback>(`/api/v1/admin/feedback/${encodeURIComponent(feedbackId)}`, {
    method: 'PATCH',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({
      status: nextStatus,
      admin_response: adminResponse,
    }),
  });
}

export function deleteAdminFeedback(
  token: string,
  feedbackId: string,
  reason: string,
): Promise<void> {
  return request<void>(`/api/v1/admin/feedback/${encodeURIComponent(feedbackId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ reason }),
  });
}
