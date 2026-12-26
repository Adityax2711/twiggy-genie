export type DietType = 'veg' | 'jain' | 'eggetarian' | 'nonveg'
export type VegType = 'veg' | 'egg' | 'nonveg'
export type OrderStatus =
  | 'pending'
  | 'confirmed'
  | 'preparing'
  | 'out_for_delivery'
  | 'delivered'
  | 'cancelled'

export interface User {
  id: string
  email: string | null
  phone_number?: string | null
  is_phone_verified?: boolean
  is_active: boolean
  created_at: string
}

export interface OTPRequestResponse {
  phone_number: string
  message: string
  expires_in_seconds: number
  resend_cooldown_seconds: number
  dev_otp?: string | null
}

export interface OTPVerifyResponse {
  access_token: string
  token_type: string
  user: User
  is_new_user: boolean
  profile_completed: boolean
}

export interface UserProfile {
  id: string
  user_id: string
  full_name: string | null
  city: string
  address: string | null
  latitude: number | null
  longitude: number | null
  diet: DietType
  allergens: string[]
  default_budget: number
  created_at: string
  updated_at: string
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  lat: number
  lng: number
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
}

export interface Dish {
  id: string
  restaurant_id: string
  name: string
  category: string | null
  veg_type: VegType
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  prep_minutes: number
  rating: number
  is_available: boolean
}

export interface CartItem {
  id: string
  dish_id: string
  dish_name: string
  veg_type: VegType
  jain_friendly: boolean
  allergens: string[]
  unit_price: number
  quantity: number
  line_total: number
  is_available: boolean
}

export interface Cart {
  id: string | null
  user_id: string
  restaurant_id: string | null
  restaurant_name: string | null
  restaurant_is_open: boolean | null
  items: CartItem[]
  item_count: number
  subtotal: number
  updated_at: string | null
}

export interface OrderPreview {
  restaurant_id: string
  restaurant_name: string
  items: {
    dish_id: string
    dish_name: string
    unit_price: number
    quantity: number
    line_total: number
  }[]
  subtotal: number
  delivery_fee: number
  tax_amount: number
  discount_amount: number
  total_amount: number
  estimated_delivery_minutes: number
  promo_code_applied: string | null
  delivery_city: string
  delivery_address: string | null
  user_budget?: number | null
  exceeds_user_budget?: boolean
  requires_high_value_confirmation?: boolean
  budget_warnings?: string[]
}

export interface OrderStatusHistoryEntry {
  id: string
  from_status: OrderStatus | null
  to_status: OrderStatus
  note: string | null
  changed_at: string
}

export interface Order {
  id: string
  user_id: string
  restaurant_id: string
  status: OrderStatus
  subtotal: number
  delivery_fee: number
  tax_amount: number
  discount_amount: number
  total_amount: number
  estimated_delivery_minutes: number
  delivery_address: string | null
  delivery_city: string
  promo_code: string | null
  notes: string | null
  created_at: string
  updated_at: string
  items: {
    id: string
    dish_id: string
    dish_name: string
    unit_price: number
    quantity: number
    line_total: number
  }[]
  status_history: OrderStatusHistoryEntry[]
}

export interface ConversationSummary {
  id: string
  user_id: string
  title: string | null
  created_at: string
  updated_at: string
}

export interface ConversationMessage {
  id: string
  role: 'user' | 'assistant' | string
  content: string
  tool_calls?: {
    tool: string
    arguments?: Record<string, unknown>
    is_error?: boolean
    result?: unknown
  }[] | null
  created_at: string
}

export interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessage[]
}

export interface SSEEvent {
  event: string
  data: Record<string, unknown>
}
