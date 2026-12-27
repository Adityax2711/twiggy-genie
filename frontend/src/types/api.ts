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
  is_active: boolean
  created_at: string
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
  preferred_cuisines?: string[]
  spice_preference?: number | null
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
  restaurant_id?: string | null
  restaurant_name?: string | null
  restaurant_cuisine?: string | null
  restaurant_is_open?: boolean | null
  dish_name: string
  veg_type: VegType
  jain_friendly: boolean
  allergens: string[]
  unit_price: number
  quantity: number
  line_total: number
  is_available: boolean
}

export interface CartRestaurantGroup {
  restaurant_id: string
  restaurant_name: string
  cuisine?: string | null
  is_open: boolean
  item_count: number
  subtotal: number
  items: CartItem[]
}

export interface Cart {
  id: string | null
  user_id: string
  restaurant_id: string | null
  restaurant_name: string | null
  restaurant_is_open: boolean | null
  restaurant_count?: number
  is_multi_restaurant?: boolean
  restaurant_groups?: CartRestaurantGroup[]
  items: CartItem[]
  item_count: number
  subtotal: number
  estimated_delivery_fee?: number
  estimated_tax?: number
  estimated_total?: number
  updated_at: string | null
}

export interface OrderLinePreview {
  dish_id: string
  restaurant_id?: string | null
  restaurant_name?: string | null
  dish_name: string
  unit_price: number
  quantity: number
  line_total: number
}

export interface OrderRestaurantGroup {
  restaurant_id: string
  restaurant_name: string
  cuisine?: string | null
  item_count: number
  subtotal: number
  items: OrderLinePreview[]
}

export interface OrderPreview {
  restaurant_id: string
  restaurant_name: string
  restaurant_count?: number
  is_multi_restaurant?: boolean
  restaurant_groups?: OrderRestaurantGroup[]
  items: OrderLinePreview[]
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
  confirmation_id?: string | null
  expires_at?: string | null
}

export interface ReorderResult {
  order_id: string
  restaurant_id: string
  restaurant_name: string
  cart: Cart
  added_items: {
    dish_id: string
    dish_name: string
    quantity: number
    current_unit_price: number
  }[]
  skipped_items: {
    dish_id: string
    dish_name: string
    reason: string
  }[]
  price_changes: {
    dish_id: string
    dish_name: string
    previous_price: number
    current_price: number
  }[]
  warnings: string[]
}

export interface RecommendedDish {
  dish_id: string
  dish_name: string
  restaurant_id: string
  restaurant_name: string
  restaurant_rating: number
  restaurant_city?: string
  restaurant_is_open: boolean
  cuisine: string
  price: number
  rating: number
  veg_type: VegType
  jain_friendly: boolean
  spice_level: number
  prep_minutes: number
  allergens: string[]
  allergen_verified?: boolean
  is_available: boolean
  estimated_delivery_fee: number
  estimated_tax: number
  estimated_final_cost: number
  estimated_delivery_minutes: number
  is_safe_for_user: boolean
  safety_note: string | null
  score?: number
  match_reasons?: string[]
  previously_ordered_count?: number
}

export interface RecommendationsResponse {
  city: string | null
  diet: DietType | null
  budget: number
  has_order_history: boolean
  unsafe_filtered_count: number
  sections: {
    recommended_for_you: RecommendedDish[]
    frequently_ordered: RecommendedDish[]
    based_on_previous_meals: RecommendedDish[]
    budget_friendly: RecommendedDish[]
    discover_new: RecommendedDish[]
    popular_vegetarian: RecommendedDish[]
    dinner_options: RecommendedDish[]
  }
}

export interface ComparedRestaurant {
  restaurant_id: string
  name: string
  city: string
  cuisine: string
  rating: number
  is_open: boolean
  open_hours: string
  price_band: number
  total_dishes: number
  safe_available_dishes: number
  min_safe_dish_price: number | null
  avg_safe_dish_price: number | null
  estimated_delivery_fee: number
  free_delivery_threshold: number
  estimated_min_order_total: number | null
  estimated_delivery_minutes: number | null
}

export interface RestaurantComparisonResponse {
  count: number
  diet_filter: DietType | null
  allergens_checked: string[]
  restaurants: ComparedRestaurant[]
  best_option: {
    restaurant_id: string
    name: string
    explanation: string
  } | null
}

export interface DishComparisonResponse {
  count: number
  query: string | null
  max_price: number | null
  diet_filter: DietType | null
  dishes: RecommendedDish[]
  best_option: {
    dish_id: string
    dish_name: string
    restaurant_name: string
    explanation: string
  } | null
}

export interface SpendingDashboardResponse {
  timezone: string
  methodology: string
  has_orders: boolean
  summary: {
    spending_this_week: number
    orders_this_week: number
    spending_this_month: number
    orders_this_month: number
    total_spending: number
    total_orders: number
    average_order_value: number
    highest_order: {
      order_id: string
      total_amount: number
      restaurant_id: string
      restaurant_name: string
      created_at: string
    } | null
    pending_orders_count: number
    delivered_orders_count: number
    cancelled_orders_count: number
    most_frequent_restaurant: {
      restaurant_id: string
      restaurant_name: string
      order_count: number
      total_spent: number
    } | null
  }
  budget: {
    per_order_budget: number
    average_order_utilization_pct: number
    orders_over_budget: number
    monthly_reference_budget: number
    monthly_utilization_pct: number
  }
  spending_by_restaurant: {
    restaurant_id: string
    restaurant_name: string
    order_count: number
    total_spent: number
  }[]
  most_frequent_dishes: {
    dish_id: string
    dish_name: string
    quantity_ordered: number
    total_spent: number
  }[]
  charts: {
    weekly_spending: { date: string; amount: number; orders: number }[]
    monthly_spending: { label: string; amount: number; orders: number }[]
    order_frequency: { date: string; amount: number; orders: number }[]
  }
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
  restaurant_name?: string | null
  restaurant_count?: number
  is_multi_restaurant?: boolean
  restaurant_groups?: OrderRestaurantGroup[]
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
    restaurant_id?: string | null
    restaurant_name?: string | null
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
