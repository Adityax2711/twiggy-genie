import { useEffect, useState } from 'react'
import {
  Clock,
  Flame,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
} from 'lucide-react'
import { api } from '../api/client'
import { FoodImage } from '../components/FoodImage'
import {
  extractRestaurantIdFromConflict,
  isDifferentRestaurantError,
  useCartConflict,
} from '../components/ReplaceCartModal'
import type { Cart, RecommendationsResponse, RecommendedDish } from '../types/api'
import { formatINR, getDietLabel, getDishImage } from '../utils/cuisineVisuals'

interface RecommendationsPageProps {
  token: string
  city: string
  onCartUpdated: (cart: Cart) => void
  onNavigateRestaurants: () => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

const SECTION_META: {
  key: keyof RecommendationsResponse['sections']
  title: string
  subtitle: string
  emptyHint: string
}[] = [
  {
    key: 'recommended_for_you',
    title: 'Recommended For You',
    subtitle: 'Ranked using your diet, allergens, budget, ratings, and preferences',
    emptyHint: 'No safe dishes found for this city.',
  },
  {
    key: 'frequently_ordered',
    title: 'Frequently Ordered',
    subtitle: 'Dishes you have ordered before that remain available and safe',
    emptyHint: 'Place your first order to unlock personalized favorites here.',
  },
  {
    key: 'based_on_previous_meals',
    title: 'Based on Your Previous Meals',
    subtitle: 'New dishes from your most-ordered cuisines',
    emptyHint: 'Order a meal once to discover related dishes from your favorite cuisines.',
  },
  {
    key: 'budget_friendly',
    title: 'Budget-Friendly Picks',
    subtitle: 'Highest-value dishes comfortably within your budget',
    emptyHint: 'No budget-friendly dishes matched your current filters.',
  },
  {
    key: 'discover_new',
    title: 'Discover Something New',
    subtitle: 'Top-rated dishes from kitchens you haven’t tried yet',
    emptyHint: 'You’ve already explored the top kitchens here!',
  },
  {
    key: 'popular_vegetarian',
    title: 'Popular Vegetarian Dishes',
    subtitle: 'Strictly verified vegetarian options safe for your allergens',
    emptyHint: 'No verified vegetarian dishes matched your restrictions.',
  },
  {
    key: 'dinner_options',
    title: 'Recommended Dinner Options',
    subtitle: 'Savory main-course meals suited for dinner',
    emptyHint: 'No savory dinner dishes matched your filters.',
  },
]

export function RecommendationsPage({
  token,
  city,
  onCartUpdated,
  onNavigateRestaurants,
  notify,
}: RecommendationsPageProps) {
  const [data, setData] = useState<RecommendationsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [addingId, setAddingId] = useState<string | null>(null)
  const cartConflict = useCartConflict()

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.getRecommendations(token, {
        city: city || undefined,
        limit_per_section: 6,
      })
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load recommendations.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [token, city])

  const handleAdd = async (dish: RecommendedDish) => {
    setAddingId(dish.dish_id)
    try {
      const updated = await api.addCartItem(token, dish.dish_id, 1)
      onCartUpdated(updated)
      notify(`Added ${dish.dish_name} to cart`)
    } catch (err) {
      if (isDifferentRestaurantError(err) && cartConflict) {
        cartConflict.requestReplaceCart({
          dishId: dish.dish_id,
          dishName: dish.dish_name,
          quantity: 1,
          newRestaurantId: dish.restaurant_id,
          newRestaurantName: dish.restaurant_name,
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
    <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
      <div className="section-head">
        <div>
          <h1 style={{ fontSize: '1.5rem', display: 'flex', alignItems: 'center', gap: 8 }}>
            <Sparkles size={22} color="var(--accent-strong)" /> Personalized Recommendations
          </h1>
          <p className="section-sub">
            Safety-first picks powered by your profile, order history, and real menu availability.
          </p>
        </div>
        <button className="btn btn-ghost btn-sm btn-pill" onClick={load} disabled={loading}>
          <RefreshCw size={14} className={loading ? 'spin' : ''} /> Refresh
        </button>
      </div>

      {data && (
        <div
          className="card"
          style={{
            padding: '12px 16px',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: 10,
            background: 'var(--accent-soft)',
            borderColor: 'rgba(242,169,0,0.35)',
          }}
        >
          <span className="pill pill-green">
            <ShieldCheck size={13} /> Diet: {getDietLabel(data.diet || undefined)}
          </span>
          <span className="pill" style={{ background: 'var(--surface)', color: 'var(--text)' }}>
            City: {data.city || 'All Cities'}
          </span>
          <span className="pill" style={{ background: 'var(--surface)', color: 'var(--text)' }}>
            Budget: {formatINR(data.budget)}
          </span>
          {data.unsafe_filtered_count > 0 && (
            <span className="pill pill-amber">
              {data.unsafe_filtered_count} unsafe/unverified dishes automatically excluded
            </span>
          )}
        </div>
      )}

      {error && (
        <div className="card" style={{ padding: 20, borderColor: 'var(--danger)', color: 'var(--danger)' }}>
          {error}
        </div>
      )}

      {loading ? (
        <div className="popular-dish-grid">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="popular-dish-card">
              <div className="skeleton" style={{ width: 100, height: 100, borderRadius: '50%' }} />
              <div className="skeleton" style={{ height: 16, width: '75%' }} />
              <div className="skeleton" style={{ height: 12, width: '50%' }} />
            </div>
          ))}
        </div>
      ) : data ? (
        SECTION_META.map((sec) => {
          const items = data.sections[sec.key]
          return (
            <section key={sec.key} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div>
                <h2 className="section-title" style={{ fontSize: '1.16rem' }}>
                  {sec.title}
                </h2>
                <p className="section-sub">{sec.subtitle}</p>
              </div>

              {items.length === 0 ? (
                <div
                  className="card"
                  style={{
                    padding: '20px 18px',
                    color: 'var(--text-secondary)',
                    fontSize: '0.86rem',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    flexWrap: 'wrap',
                    gap: 10,
                  }}
                >
                  <span>{sec.emptyHint}</span>
                  {(sec.key === 'frequently_ordered' || sec.key === 'based_on_previous_meals') && (
                    <button className="btn btn-subtle btn-sm btn-pill" onClick={onNavigateRestaurants}>
                      Browse Kitchens
                    </button>
                  )}
                </div>
              ) : (
                <div className="popular-dish-grid">
                  {items.map((dish) => (
                    <article key={`${sec.key}-${dish.dish_id}`} className="popular-dish-card">
                      <div className="popular-dish-top-meta">
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                          <span className={`diet-dot ${dish.veg_type}`} title={dish.veg_type} />
                          {dish.jain_friendly && (
                            <span className="pill pill-green" style={{ padding: '2px 7px', fontSize: '0.68rem' }}>
                              Jain
                            </span>
                          )}
                        </div>
                        <span className="pill pill-accent" style={{ padding: '2px 8px', fontSize: '0.72rem' }}>
                          <Star size={11} fill="currentColor" /> {dish.rating.toFixed(1)}
                        </span>
                      </div>

                      <div className="dish-circle-wrap">
                        <FoodImage
                          src={getDishImage(dish.dish_name, dish.cuisine)}
                          alt={dish.dish_name}
                          className="dish-circle-img"
                        />
                      </div>

                      <div style={{ width: '100%', minWidth: 0 }}>
                        <h3 className="popular-dish-name">{dish.dish_name}</h3>
                        <div className="popular-dish-restaurant">
                          {dish.restaurant_name} · {dish.cuisine}
                        </div>
                      </div>

                      {dish.match_reasons && dish.match_reasons.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, justifyContent: 'center' }}>
                          {dish.match_reasons.slice(0, 2).map((reason) => (
                            <span
                              key={reason}
                              className="pill pill-green"
                              style={{ fontSize: '0.68rem', padding: '2px 7px' }}
                            >
                              {reason}
                            </span>
                          ))}
                        </div>
                      )}

                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', justifyContent: 'center' }}>
                        <span className="pill pill-neutral" style={{ fontSize: '0.68rem' }}>
                          <Clock size={10} /> {dish.estimated_delivery_minutes}m ETA
                        </span>
                        <span className="pill pill-neutral" style={{ fontSize: '0.68rem' }}>
                          <Flame size={10} /> Spice {dish.spice_level}/5
                        </span>
                      </div>

                      <div className="popular-dish-footer">
                        <div style={{ textAlign: 'left' }}>
                          <div className="price-tag">{formatINR(dish.price)}</div>
                          <div style={{ fontSize: '0.68rem', color: 'var(--text-secondary)' }}>
                            Est. {formatINR(dish.estimated_final_cost)} total
                          </div>
                        </div>
                        <button
                          className="add-round-btn"
                          disabled={!dish.restaurant_is_open || !dish.is_available || addingId === dish.dish_id}
                          onClick={() => handleAdd(dish)}
                        >
                          <Plus size={14} /> {addingId === dish.dish_id ? 'Adding...' : 'Add'}
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )
        })
      ) : null}
    </div>
  )
}
