import type {
  Cart,
  ConversationDetail,
  ConversationSummary,
  DietType,
  Dish,
  OTPRequestResponse,
  OTPVerifyResponse,
  Order,
  OrderPreview,
  OrderStatus,
  Restaurant,
  SSEEvent,
  User,
  UserProfile,
} from '../types/api'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || ''

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  })

  if (res.status === 204) {
    return undefined as T
  }

  const contentType = res.headers.get('content-type') || ''
  const data = contentType.includes('application/json') ? await res.json() : await res.text()

  if (!res.ok) {
    const detail =
      typeof data === 'object' && data && 'detail' in data
        ? typeof (data as { detail: unknown }).detail === 'string'
          ? (data as { detail: string }).detail
          : JSON.stringify((data as { detail: unknown }).detail)
        : `Request failed (${res.status})`
    throw new ApiError(res.status, detail)
  }
  return data as T
}

export const api = {
  // MSG91 OTP Widget Server-Side Verification (Primary)
  verifyMsg91Widget: (phone_number: string, access_token: string) =>
    apiFetch<OTPVerifyResponse>('/api/auth/otp/msg91/verify', {
      method: 'POST',
      body: JSON.stringify({ phone_number, access_token }),
    }),

  // Phone OTP Auth (Fallback / Local Dev)
  requestOtp: (phone_number: string) =>
    apiFetch<OTPRequestResponse>('/api/auth/otp/request', {
      method: 'POST',
      body: JSON.stringify({ phone_number }),
    }),

  verifyOtp: (phone_number: string, otp: string) =>
    apiFetch<OTPVerifyResponse>('/api/auth/otp/verify', {
      method: 'POST',
      body: JSON.stringify({ phone_number, otp }),
    }),

  completeProfile: (
    token: string,
    payload: {
      full_name?: string | null
      email?: string | null
      city: string
      address?: string | null
      diet: DietType
      allergens: string[]
      default_budget: number
    },
  ) =>
    apiFetch<UserProfile>(
      '/api/profile/complete',
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  // Legacy Email Auth & Eval Demo
  signup: (payload: {
    email: string
    password: string
    full_name?: string | null
    city: string
    address?: string | null
    diet: DietType
    allergens: string[]
    default_budget: number
  }) =>
    apiFetch<{ user: User; profile: UserProfile; access_token: string }>(
      '/api/auth/signup',
      { method: 'POST', body: JSON.stringify(payload) },
    ),

  login: (email: string, password: string) =>
    apiFetch<{ access_token: string }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  quickDemoToken: (payload: {
    diet: DietType
    allergens: string[]
    city: string
    budget: number
  }) =>
    apiFetch<{ token: string }>('/api/eval/token', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: (token: string) => apiFetch<User>('/api/auth/me', {}, token),

  // Profile
  getProfile: (token: string) => apiFetch<UserProfile>('/api/profile', {}, token),
  updateProfile: (
    token: string,
    payload: Partial<
      Pick<UserProfile, 'full_name' | 'city' | 'address' | 'diet' | 'allergens' | 'default_budget'>
    >,
  ) =>
    apiFetch<UserProfile>(
      '/api/profile',
      { method: 'PUT', body: JSON.stringify(payload) },
      token,
    ),

  // Restaurants & Menu
  listRestaurants: (params: {
    city?: string
    cuisine?: string
    is_open?: boolean
    q?: string
    limit?: number
  }) => {
    const qs = new URLSearchParams()
    if (params.city) qs.set('city', params.city)
    if (params.cuisine) qs.set('cuisine', params.cuisine)
    if (params.is_open !== undefined) qs.set('is_open', String(params.is_open))
    if (params.q) qs.set('q', params.q)
    qs.set('limit', String(params.limit ?? 120))
    return apiFetch<{ total: number; items: Restaurant[] }>(`/api/restaurants?${qs.toString()}`)
  },

  getRestaurantMenu: (
    restaurantId: string,
    params: { veg_type?: string; jain_friendly?: boolean; q?: string } = {},
  ) => {
    const qs = new URLSearchParams()
    if (params.veg_type) qs.set('veg_type', params.veg_type)
    if (params.jain_friendly) qs.set('jain_friendly', 'true')
    if (params.q) qs.set('q', params.q)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return apiFetch<{ restaurant: Restaurant; total: number; items: Dish[] }>(
      `/api/restaurants/${restaurantId}/menu${suffix}`,
    )
  },

  // Cart
  getCart: (token: string) => apiFetch<Cart>('/api/cart', {}, token),
  addCartItem: (token: string, dish_id: string, quantity = 1) =>
    apiFetch<Cart>(
      '/api/cart/items',
      { method: 'POST', body: JSON.stringify({ dish_id, quantity }) },
      token,
    ),
  updateCartItem: (token: string, dish_id: string, quantity: number) =>
    apiFetch<Cart>(
      `/api/cart/items/${dish_id}`,
      { method: 'PUT', body: JSON.stringify({ quantity }) },
      token,
    ),
  removeCartItem: (token: string, dish_id: string) =>
    apiFetch<Cart>(`/api/cart/items/${dish_id}`, { method: 'DELETE' }, token),
  clearCart: (token: string) =>
    apiFetch<Cart>('/api/cart', { method: 'DELETE' }, token),

  // Orders
  previewOrder: (token: string, promo_code?: string) =>
    apiFetch<OrderPreview>(
      '/api/orders/preview',
      { method: 'POST', body: JSON.stringify(promo_code ? { promo_code } : {}) },
      token,
    ),
  placeOrder: (
    token: string,
    payload: { promo_code?: string; notes?: string; confirm_high_value?: boolean } = {},
  ) =>
    apiFetch<Order>(
      '/api/orders',
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),
  listOrders: (token: string) =>
    apiFetch<{ total: number; items: Order[] }>('/api/orders?limit=50', {}, token),
  updateOrderStatus: (token: string, orderId: string, status: OrderStatus, note?: string) =>
    apiFetch<Order>(
      `/api/orders/${orderId}/status`,
      { method: 'POST', body: JSON.stringify({ status, note }) },
      token,
    ),
  cancelOrder: (token: string, orderId: string, note?: string) =>
    apiFetch<Order>(
      `/api/orders/${orderId}/cancel`,
      { method: 'POST', body: JSON.stringify({ note }) },
      token,
    ),

  // Conversations
  listConversations: (token: string) =>
    apiFetch<{ total: number; items: ConversationSummary[] }>(
      '/api/chat/conversations?limit=50',
      {},
      token,
    ),
  getConversation: (token: string, conversationId: string) =>
    apiFetch<ConversationDetail>(`/api/chat/conversations/${conversationId}`, {}, token),
  deleteConversation: (token: string, conversationId: string) =>
    apiFetch<void>(`/api/chat/conversations/${conversationId}`, { method: 'DELETE' }, token),
}

export async function streamChat(
  token: string,
  payload: { message: string; conversation_id?: string | null },
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
    signal,
  })

  if (!res.ok) {
    let message = `Chat stream failed (${res.status})`
    try {
      const errJson = await res.json()
      if (errJson?.detail) message = String(errJson.detail)
    } catch {
      // ignore non-JSON error
    }
    throw new ApiError(res.status, message)
  }

  if (!res.body) {
    throw new Error('Streaming response body is unavailable.')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const processBlock = (block: string) => {
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }
    if (!dataLines.length) return
    try {
      const parsed = JSON.parse(dataLines.join('\n'))
      onEvent({ event: eventName, data: parsed })
    } catch {
      onEvent({ event: eventName, data: { raw: dataLines.join('\n') } })
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split(/\r?\n\r?\n/)
    buffer = blocks.pop() || ''
    for (const block of blocks) {
      if (block.trim()) processBlock(block)
    }
  }
  if (buffer.trim()) {
    processBlock(buffer)
  }
}
