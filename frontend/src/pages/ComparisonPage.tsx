import { useEffect, useState, type FormEvent } from 'react'
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Plus,
  Scale,
  Search,
  ShieldAlert,
  Star,
} from 'lucide-react'
import { api } from '../api/client'
import {
  extractRestaurantIdFromConflict,
  isDifferentRestaurantError,
  useCartConflict,
} from '../components/ReplaceCartModal'
import type {
  Cart,
  DishComparisonResponse,
  RestaurantComparisonResponse,
} from '../types/api'
import { CUISINES, formatINR } from '../utils/cuisineVisuals'

interface ComparisonPageProps {
  token: string
  city: string
  initialQuery?: string | null
  onConsumeInitialQuery?: () => void
  onCartUpdated: (cart: Cart) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function ComparisonPage({
  token,
  city,
  initialQuery,
  onConsumeInitialQuery,
  onCartUpdated,
  notify,
}: ComparisonPageProps) {
  const [mode, setMode] = useState<'dishes' | 'restaurants'>('dishes')
  const [query, setQuery] = useState(initialQuery || 'paneer')
  const [cuisine, setCuisine] = useState('')
  const [maxPrice, setMaxPrice] = useState('350')
  const [dishData, setDishData] = useState<DishComparisonResponse | null>(null)
  const [restData, setRestData] = useState<RestaurantComparisonResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [addingId, setAddingId] = useState<string | null>(null)
  const cartConflict = useCartConflict()

  const runComparison = async () => {
    setLoading(true)
    setError(null)
    try {
      if (mode === 'dishes') {
        const parsedMax = maxPrice.trim() ? Number(maxPrice.trim()) : undefined
        const res = await api.compareDishes(token, {
          q: query.trim() || undefined,
          cuisine: cuisine || undefined,
          city: city || undefined,
          max_price: parsedMax && parsedMax > 0 ? parsedMax : undefined,
          limit: 10,
        })
        setDishData(res)
      } else {
        const res = await api.compareRestaurants(token, {
          city: city || undefined,
          cuisine: cuisine || undefined,
          limit: 5,
        })
        setRestData(res)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Comparison failed.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (initialQuery) {
      setMode('dishes')
      setQuery(initialQuery)
      onConsumeInitialQuery?.()
    }
  }, [initialQuery])

  useEffect(() => {
    runComparison()
  }, [mode, city])

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    runComparison()
  }

  const handleAdd = async (
    dishId: string,
    dishName: string,
    restaurantId?: string,
    restaurantName?: string,
  ) => {
    setAddingId(dishId)
    try {
      const updated = await api.addCartItem(token, dishId, 1)
      onCartUpdated(updated)
      notify(`Added ${dishName} to cart`)
    } catch (err) {
      if (isDifferentRestaurantError(err) && cartConflict) {
        cartConflict.requestReplaceCart({
          dishId,
          dishName,
          quantity: 1,
          newRestaurantId: restaurantId,
          newRestaurantName: restaurantName,
          currentRestaurantId: extractRestaurantIdFromConflict(err instanceof Error ? err.message : ''),
        })
      } else {
        notify(err instanceof Error ? err.message : 'Could not add dish', 'error')
      }
    } finally {
      setAddingId(null)
    }
  }

  const bestOption = mode === 'dishes' ? dishData?.best_option : restData?.best_option

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="section-head">
        <div>
          <h1 style={{ fontSize: '1.5rem', display: 'flex', alignItems: 'center', gap: 8 }}>
            <Scale size={22} color="var(--accent-strong)" /> Compare Dishes & Restaurants
          </h1>
          <p className="section-sub">
            Structured side-by-side comparison with server-verified pricing, GST, delivery fees, and safety checks.
          </p>
        </div>

        <div className="auth-mode-tabs" style={{ marginBottom: 0, width: 250 }}>
          <button
            type="button"
            className={`auth-mode-tab ${mode === 'dishes' ? 'active' : ''}`}
            onClick={() => setMode('dishes')}
          >
            Dishes
          </button>
          <button
            type="button"
            className={`auth-mode-tab ${mode === 'restaurants' ? 'active' : ''}`}
            onClick={() => setMode('restaurants')}
          >
            Restaurants
          </button>
        </div>
      </div>

      <form className="card filter-bar" onSubmit={handleSubmit}>
        {mode === 'dishes' ? (
          <div style={{ position: 'relative' }}>
            <Search
              size={15}
              style={{
                position: 'absolute',
                left: 11,
                top: '50%',
                transform: 'translateY(-50%)',
                color: 'var(--text-secondary)',
              }}
            />
            <input
              className="input"
              style={{ paddingLeft: 34 }}
              placeholder="Dish keyword (e.g., paneer, dosa, biryani)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        ) : (
          <div style={{ fontSize: '0.86rem', fontWeight: 600, color: 'var(--text-secondary)', padding: '0 6px' }}>
            Comparing top kitchens in {city || 'All Cities'}
          </div>
        )}

        <select className="select" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
          <option value="">All Cuisines</option>
          {CUISINES.map((c) => (
            <option key={c.name} value={c.name}>
              {c.name}
            </option>
          ))}
        </select>

        {mode === 'dishes' ? (
          <input
            className="input"
            type="number"
            min={50}
            placeholder="Max price (₹)"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
          />
        ) : (
          <span />
        )}

        <button className="btn btn-accent btn-pill btn-sm" type="submit" disabled={loading}>
          {loading ? 'Comparing...' : 'Compare'}
        </button>
      </form>

      {error && (
        <div className="card" style={{ padding: 18, borderColor: 'var(--danger)', color: 'var(--danger)' }}>
          {error}
        </div>
      )}

      {bestOption && (
        <div
          className="card"
          style={{
            padding: '15px 18px',
            background: 'var(--green-soft)',
            borderColor: 'rgba(32,166,83,0.35)',
            display: 'flex',
            alignItems: 'center',
            gap: 12,
          }}
        >
          <div
            style={{
              width: 38,
              height: 38,
              borderRadius: 12,
              background: 'var(--green)',
              color: '#fff',
              display: 'grid',
              placeItems: 'center',
              flexShrink: 0,
            }}
          >
            <Award size={20} />
          </div>
          <div>
            <div style={{ fontWeight: 800, fontSize: '0.94rem', color: 'var(--green-dark)' }}>
              Best Match for Your Criteria
            </div>
            <div style={{ fontSize: '0.84rem', color: 'var(--text)', marginTop: 2 }}>
              {bestOption.explanation}
            </div>
          </div>
        </div>
      )}

      {mode === 'dishes' ? (
        <div className="card" style={{ overflowX: 'auto' }}>
          {loading ? (
            <div style={{ padding: 24 }}>
              <div className="skeleton" style={{ height: 180 }} />
            </div>
          ) : !dishData || dishData.dishes.length === 0 ? (
            <div style={{ padding: 32, textAlign: 'center', color: 'var(--text-secondary)' }}>
              No dishes found matching your comparison criteria. Try widening your max price or search term.
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Dish & Restaurant</th>
                  <th>Rating</th>
                  <th>Dish Price</th>
                  <th>Delivery + GST</th>
                  <th>Est. Total</th>
                  <th>Diet / Allergens</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {dishData.dishes.map((d) => (
                  <tr
                    key={d.dish_id}
                    className={
                      bestOption && 'dish_id' in bestOption && bestOption.dish_id === d.dish_id
                        ? 'best-row'
                        : ''
                    }
                  >
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                        <span className={`diet-dot ${d.veg_type}`} />
                        <div>
                          <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>{d.dish_name}</div>
                          <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                            {d.restaurant_name} · {d.cuisine}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td>
                      <span className="pill pill-accent">
                        <Star size={10} fill="currentColor" /> {d.rating.toFixed(1)}
                      </span>
                    </td>
                    <td>
                      <strong>{formatINR(d.price)}</strong>
                    </td>
                    <td style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                      {d.estimated_delivery_fee === 0 ? 'FREE' : formatINR(d.estimated_delivery_fee)} +{' '}
                      {formatINR(d.estimated_tax)}
                    </td>
                    <td>
                      <strong style={{ fontFamily: 'var(--font-display)', fontSize: '0.95rem' }}>
                        {formatINR(d.estimated_final_cost)}
                      </strong>
                    </td>
                    <td>
                      {!d.is_safe_for_user ? (
                        <span className="pill pill-danger" title={d.safety_note || 'Blocked'}>
                          <AlertTriangle size={11} /> Unsafe
                        </span>
                      ) : d.allergen_verified === false ? (
                        <span
                          className="pill pill-amber"
                          title="Allergen information is missing or unverified for this dish."
                        >
                          <ShieldAlert size={11} /> UNVERIFIED
                        </span>
                      ) : (
                        <span className="pill pill-green">
                          <CheckCircle2 size={11} /> Safe
                          {d.jain_friendly ? ' · Jain' : ''}
                        </span>
                      )}
                      {d.allergens.length > 0 && (
                        <div style={{ fontSize: '0.68rem', color: 'var(--text-secondary)', marginTop: 3 }}>
                          {d.allergens.join(', ')}
                        </div>
                      )}
                    </td>
                    <td>
                      <button
                        className="add-round-btn"
                        style={{ padding: '6px 11px', fontSize: '0.76rem' }}
                        disabled={
                          !d.is_safe_for_user ||
                          !d.is_available ||
                          !d.restaurant_is_open ||
                          addingId === d.dish_id
                        }
                        onClick={() =>
                          handleAdd(d.dish_id, d.dish_name, d.restaurant_id, d.restaurant_name)
                        }
                      >
                        <Plus size={12} /> {addingId === d.dish_id ? '...' : 'Add'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : (
        <div className="card" style={{ overflowX: 'auto' }}>
          {loading ? (
            <div style={{ padding: 24 }}>
              <div className="skeleton" style={{ height: 180 }} />
            </div>
          ) : !restData || restData.restaurants.length === 0 ? (
            <div style={{ padding: 32, textAlign: 'center', color: 'var(--text-secondary)' }}>
              No restaurants found to compare.
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Restaurant</th>
                  <th>Rating</th>
                  <th>Status</th>
                  <th>Safe Dishes</th>
                  <th>Min / Avg Safe Price</th>
                  <th>Delivery Fee</th>
                  <th>Est. ETA</th>
                </tr>
              </thead>
              <tbody>
                {restData.restaurants.map((r) => (
                  <tr
                    key={r.restaurant_id}
                    className={
                      bestOption &&
                      'restaurant_id' in bestOption &&
                      bestOption.restaurant_id === r.restaurant_id
                        ? 'best-row'
                        : ''
                    }
                  >
                    <td>
                      <div style={{ fontWeight: 700, fontSize: '0.9rem' }}>{r.name}</div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                        {r.cuisine} · {r.city} · {'₹'.repeat(r.price_band)}
                      </div>
                    </td>
                    <td>
                      <span className="pill pill-accent">
                        <Star size={10} fill="currentColor" /> {r.rating.toFixed(1)}
                      </span>
                    </td>
                    <td>
                      <span className={`pill ${r.is_open ? 'pill-green' : 'pill-danger'}`}>
                        {r.is_open ? 'Open' : 'Closed'}
                      </span>
                    </td>
                    <td>
                      <strong>{r.safe_available_dishes}</strong> / {r.total_dishes}
                    </td>
                    <td>
                      {r.min_safe_dish_price !== null
                        ? `${formatINR(r.min_safe_dish_price)} / ${formatINR(r.avg_safe_dish_price ?? 0)}`
                        : '—'}
                    </td>
                    <td>
                      {r.estimated_delivery_fee === 0
                        ? 'FREE'
                        : `${formatINR(r.estimated_delivery_fee)} (Free ≥ ${formatINR(r.free_delivery_threshold)})`}
                    </td>
                    <td>
                      {r.estimated_delivery_minutes ? `~${r.estimated_delivery_minutes} mins` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}
