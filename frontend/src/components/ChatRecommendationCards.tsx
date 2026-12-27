import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Plus,
  Scale,
  ShieldAlert,
  Star,
  Store,
} from 'lucide-react'
import { api } from '../api/client'
import {
  extractRestaurantIdFromConflict,
  isDifferentRestaurantError,
  useCartConflict,
} from './ReplaceCartModal'
import type { Cart, ConversationMessage } from '../types/api'
import { formatINR } from '../utils/cuisineVisuals'

export interface ChatRecCard {
  dish_id: string
  dish_name: string
  restaurant_id: string
  restaurant_name: string
  restaurant_rating?: number
  restaurant_is_open: boolean
  cuisine: string
  price: number
  rating: number
  veg_type: string
  jain_friendly: boolean
  spice_level?: number
  prep_minutes?: number
  allergens: string[]
  allergen_verified: boolean
  is_available: boolean
  is_safe_for_user: boolean
  safety_note?: string | null
  estimated_final_cost?: number
  reason?: string
}

/**
 * Reconstruct real recommendation cards from saved MCP get_menu tool_calls
 * so reloaded conversation threads display accurate, non-mocked cards.
 */
export function extractCardsFromToolCalls(
  toolCalls: ConversationMessage['tool_calls'],
  limit = 4,
): ChatRecCard[] {
  if (!toolCalls || !toolCalls.length) return []
  const out: ChatRecCard[] = []
  const seen = new Set<string>()
  for (const tc of toolCalls) {
    if (!tc || tc.is_error || tc.tool !== 'get_menu') continue
    const res = tc.result as Record<string, unknown> | undefined
    if (!res || !Array.isArray(res.dishes)) continue
    const rest = (res.restaurant || {}) as Record<string, unknown>
    for (const raw of res.dishes) {
      if (!raw || typeof raw !== 'object') continue
      const d = raw as Record<string, unknown>
      const id = String(d.id || '')
      if (!id || seen.has(id)) continue
      seen.add(id)
      const allergens = Array.isArray(d.allergens)
        ? d.allergens.map((a) => String(a))
        : []
      const allergenVerified =
        Array.isArray(d.allergens) &&
        !allergens.some((a) => ['unknown', 'unverified'].includes(a.toLowerCase()))
      const isSafe = Boolean(d.is_safe_for_user)
      const isAvail = Boolean(d.is_available)
      const isOpen = rest.is_open !== false
      const rating = Number(d.rating || 0)
      const price = Number(d.price || 0)
      out.push({
        dish_id: id,
        dish_name: String(d.name || id),
        restaurant_id: String(d.restaurant_id || rest.id || ''),
        restaurant_name: String(rest.name || rest.id || ''),
        restaurant_rating: Number(rest.rating || 0),
        restaurant_is_open: isOpen,
        cuisine: String(rest.cuisine || ''),
        price,
        rating,
        veg_type: String(d.veg_type || 'veg'),
        jain_friendly: Boolean(d.jain_friendly),
        spice_level: Number(d.spice_level || 0),
        prep_minutes: Number(d.prep_minutes || 0),
        allergens,
        allergen_verified: allergenVerified,
        is_available: isAvail,
        is_safe_for_user: isSafe,
        safety_note: d.safety_warning ? String(d.safety_warning) : null,
        reason: !isSafe
          ? String(d.safety_warning || 'Blocked by your dietary/allergen guardrails')
          : d.jain_friendly
            ? 'Verified Jain-friendly & available'
            : rating >= 4.4
              ? `Highly rated (${rating.toFixed(1)}★) & safe for your profile`
              : 'Available & verified safe for your profile',
      })
    }
  }
  out.sort(
    (a, b) =>
      Number(b.is_safe_for_user) - Number(a.is_safe_for_user) ||
      Number(b.is_available && b.restaurant_is_open) -
        Number(a.is_available && a.restaurant_is_open) ||
      b.rating - a.rating,
  )
  return out.slice(0, limit)
}

interface ChatRecommendationCardsProps {
  token: string
  cards: ChatRecCard[]
  compact?: boolean
  onViewMenu: (restaurantId: string) => void
  onCompare: (dishQuery: string) => void
  onCartUpdated: (cart: Cart) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function ChatRecommendationCards({
  token,
  cards,
  compact = false,
  onViewMenu,
  onCompare,
  onCartUpdated,
  notify,
}: ChatRecommendationCardsProps) {
  const [addingId, setAddingId] = useState<string | null>(null)
  const cartConflict = useCartConflict()

  if (!cards.length) return null

  const handleAdd = async (card: ChatRecCard) => {
    setAddingId(card.dish_id)
    try {
      const updated = await api.addCartItem(token, card.dish_id, 1)
      onCartUpdated(updated)
      notify(`Added ${card.dish_name} to cart`)
    } catch (err) {
      if (isDifferentRestaurantError(err) && cartConflict) {
        cartConflict.requestReplaceCart({
          dishId: card.dish_id,
          dishName: card.dish_name,
          quantity: 1,
          newRestaurantId: card.restaurant_id,
          newRestaurantName: card.restaurant_name,
          currentRestaurantId: extractRestaurantIdFromConflict(err instanceof Error ? err.message : ''),
        })
      } else {
        notify(err instanceof Error ? err.message : 'Could not add dish', 'error')
      }
    } finally {
      setAddingId(null)
    }
  }

  return (
    <div className={`chat-rec-grid ${compact ? 'compact' : ''}`}>
      {cards.map((card) => {
        const canOrder =
          card.is_safe_for_user && card.is_available && card.restaurant_is_open
        return (
          <div key={card.dish_id} className="chat-rec-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5, minWidth: 0 }}>
                <span className={`diet-dot ${card.veg_type}`} title={card.veg_type} />
                {card.jain_friendly && (
                  <span className="pill pill-green" style={{ padding: '1px 6px', fontSize: '0.66rem' }}>
                    Jain
                  </span>
                )}
                <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {card.cuisine || card.restaurant_name}
                </span>
              </div>
              {card.rating > 0 && (
                <span className="pill pill-accent" style={{ padding: '2px 7px', fontSize: '0.68rem' }}>
                  <Star size={10} fill="currentColor" /> {card.rating.toFixed(1)}
                </span>
              )}
            </div>

            <div>
              <div style={{ fontWeight: 800, fontSize: '0.88rem', color: 'var(--text)', lineHeight: 1.25 }}>
                {card.dish_name}
              </div>
              <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)', marginTop: 1 }}>
                {card.restaurant_name}
              </div>
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              <span
                className={`pill ${
                  !card.restaurant_is_open || !card.is_available ? 'pill-danger' : 'pill-neutral'
                }`}
                style={{ fontSize: '0.66rem', padding: '2px 6px' }}
              >
                {!card.restaurant_is_open
                  ? 'Kitchen Closed'
                  : card.is_available
                    ? 'Available'
                    : 'Out of Stock'}
              </span>

              {!card.is_safe_for_user ? (
                <span className="pill pill-danger" style={{ fontSize: '0.66rem', padding: '2px 6px' }}>
                  <AlertTriangle size={10} /> Unsafe / Blocked
                </span>
              ) : card.allergen_verified ? (
                <span className="pill pill-green" style={{ fontSize: '0.66rem', padding: '2px 6px' }}>
                  <CheckCircle2 size={10} /> Allergen Checked
                </span>
              ) : (
                <span className="pill pill-amber" style={{ fontSize: '0.66rem', padding: '2px 6px' }}>
                  <ShieldAlert size={10} /> Unverified
                </span>
              )}
            </div>

            {card.allergens.length > 0 && (
              <div style={{ fontSize: '0.68rem', color: 'var(--nonveg)', fontWeight: 600 }}>
                Allergens: {card.allergens.join(', ')}
              </div>
            )}

            {card.reason && (
              <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', lineHeight: 1.35 }}>
                {card.reason}
              </div>
            )}

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginTop: 2 }}>
              <div>
                <strong style={{ fontFamily: 'var(--font-display)', fontSize: '0.94rem' }}>
                  {formatINR(card.price)}
                </strong>
                {card.estimated_final_cost ? (
                  <span style={{ fontSize: '0.68rem', color: 'var(--text-secondary)', marginLeft: 5 }}>
                    (~{formatINR(card.estimated_final_cost)} w/ fees)
                  </span>
                ) : null}
              </div>
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 2 }}>
              <button
                type="button"
                className="add-round-btn"
                style={{ padding: '5px 10px', fontSize: '0.72rem' }}
                disabled={!canOrder || addingId === card.dish_id}
                onClick={() => handleAdd(card)}
              >
                <Plus size={12} /> {addingId === card.dish_id ? '...' : 'Add to Cart'}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm btn-pill"
                style={{ padding: '4px 9px', fontSize: '0.71rem' }}
                onClick={() => onViewMenu(card.restaurant_id)}
              >
                <Store size={11} /> View Menu
              </button>
              <button
                type="button"
                className="btn btn-subtle btn-sm btn-pill"
                style={{ padding: '4px 9px', fontSize: '0.71rem' }}
                onClick={() => onCompare(card.dish_name.split(' ')[0] || card.cuisine)}
              >
                <Scale size={11} /> Compare
              </button>
            </div>
          </div>
        )
      })}
    </div>
  )
}
