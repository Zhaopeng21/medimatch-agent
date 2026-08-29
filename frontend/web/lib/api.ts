export type User = {
  id: string;
  email: string;
  display_name: string | null;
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
    } | null;
    throw new ApiError(
      body?.detail ?? 'The server could not complete your request.',
      response.status,
    );
  }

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
