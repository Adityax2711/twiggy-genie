import { useEffect, useState } from 'react'
import { ArrowLeft, Clock, Flame, Plus, Search, Star } from 'lucide-react'
import { api } from '../api/client'
import { FoodImage } from '../components/FoodImage'
import type { Cart, Dish, Restaurant } from '../types/api'
import {
  CITIES,
  CUISINES,
  formatINR,
  getCuisineMeta,
  getDishImage,
} from '../utils/cuisineVisuals'

interface RestaurantsPageProps {
  token: string
  defaultCity: string
  preloadedRestaurants?: Restaurant[]
  initialCuisine: string | null
  initialQuery: string | null
  initialRestaurant: Restaurant | null
  onClearInitialSelection: () => void
  onCartUpdated: (cart: Cart) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function RestaurantsPage({
  token,
  defaultCity,
  preloadedRestaurants,
  initialCuisine,
  initialQuery,
  initialRestaurant,
  onClearInitialSelection,
  onCartUpdated,
  notify,
}: RestaurantsPageProps) {
  const [city, setCity] = useState(defaultCity || '')
  const [cuisine, setCuisine] = useState(initialCuisine || '')
  const [query, setQuery] = useState(initialQuery || '')
  const [debouncedQuery, setDebouncedQuery] = useState(initialQuery || '')
  const [openOnly, setOpenOnly] = useState(true)
  const [restaurants, setRestaurants] = useState<Restaurant[]>(preloadedRestaurants || [])
  const [loading, setLoading] = useState(!preloadedRestaurants?.length)

  const [selected, setSelected] = useState<Restaurant | null>(initialRestaurant)
  const [menu, setMenu] = useState<Dish[]>([])
  const [loadingMenu, setLoadingMenu] = useState(false)
  const [vegFilter, setVegFilter] = useState('')
  const [jainOnly, setJainOnly] = useState(false)
  const [menuQuery, setMenuQuery] = useState('')
  const [debouncedMenuQuery, setDebouncedMenuQuery] = useState('')
  const [addingDishId, setAddingDishId] = useState<string | null>(null)

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedQuery(query.trim()), 280)
    return () => window.clearTimeout(t)
  }, [query])

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedMenuQuery(menuQuery.trim()), 280)
    return () => window.clearTimeout(t)
  }, [menuQuery])

  useEffect(() => {
    setCity(defaultCity || '')
  }, [defaultCity])

  useEffect(() => {
    if (initialCuisine !== null) {
      setCuisine(initialCuisine)
      setSelected(null)
      onClearInitialSelection()
    }
  }, [initialCuisine])

  useEffect(() => {
    if (initialQuery !== null) {
      setQuery(initialQuery)
      setSelected(null)
      onClearInitialSelection()
    }
  }, [initialQuery])

  useEffect(() => {
    if (initialRestaurant !== null) {
      setSelected(initialRestaurant)
      onClearInitialSelection()
    }
  }, [initialRestaurant])

  useEffect(() => {
    // Reuse preloaded catalog in memory when no search text is entered (instant tab open!)
    if (preloadedRestaurants && preloadedRestaurants.length > 0 && !debouncedQuery) {
      const filtered = preloadedRestaurants.filter((r) => {
        if (city && r.city.toLowerCase() !== city.toLowerCase()) return false
        if (cuisine && r.cuisine.toLowerCase() !== cuisine.toLowerCase()) return false
        if (openOnly && !r.is_open) return false
        return true
      })
      setRestaurants(filtered)
      setLoading(false)
      return
    }

    let cancelled = false
    setLoading(true)
    api
      .listRestaurants({
        city: city || undefined,
        cuisine: cuisine || undefined,
        is_open: openOnly ? true : undefined,
        q: debouncedQuery || undefined,
        limit: 120,
      })
      .then((res) => {
        if (!cancelled) setRestaurants(res.items)
      })
      .catch((err) => {
        if (!cancelled) {
          notify(err instanceof Error ? err.message : 'Failed to load restaurants', 'error')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [preloadedRestaurants, city, cuisine, openOnly, debouncedQuery])

  useEffect(() => {
    if (!selected) return
    let cancelled = false
    setLoadingMenu(true)
    api
      .getRestaurantMenu(selected.id, {
        veg_type: vegFilter || undefined,
        jain_friendly: jainOnly || undefined,
        q: debouncedMenuQuery || undefined,
      })
      .then((res) => {
        if (!cancelled) setMenu(res.items)
      })
      .catch((err) => {
        if (!cancelled) {
          notify(err instanceof Error ? err.message : 'Failed to load menu', 'error')
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingMenu(false)
      })
    return () => {
      cancelled = true
    }
  }, [selected?.id, vegFilter, jainOnly, debouncedMenuQuery])

  const handleAddToCart = async (dish: Dish) => {
    setAddingDishId(dish.id)
    try {
      const updated = await api.addCartItem(token, dish.id, 1)
      onCartUpdated(updated)
      notify(`Added ${dish.name} to cart`)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not add dish', 'error')
    } finally {
      setAddingDishId(null)
    }
  }

  if (selected) {
    const meta = getCuisineMeta(selected.cuisine)
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <button
            className="btn btn-ghost btn-sm btn-pill"
            onClick={() => {
              setSelected(null)
              setVegFilter('')
              setJainOnly(false)
              setMenuQuery('')
            }}
          >
            <ArrowLeft size={15} /> All Restaurants
          </button>
        </div>

        <div className="card" style={{ overflow: 'hidden', borderRadius: 'var(--radius-lg)' }}>
          <div style={{ height: 185, position: 'relative', overflow: 'hidden', background: 'var(--bg-warm)' }} className="restaurant-cover">
            <FoodImage
              src={meta.image}
              alt={selected.name}
              loading="eager"
            />
            <div className="restaurant-cover-badges">
              <span className="pill" style={{ background: 'rgba(255,255,255,0.96)', color: 'var(--text)' }}>
                {selected.cuisine} · {selected.city}
              </span>
              <span className={`pill ${selected.is_open ? 'pill-green' : 'pill-danger'}`}>
                {selected.is_open ? 'Open Now' : 'Currently Closed'}
              </span>
            </div>
          </div>
          <div
            style={{
              padding: '18px 22px',
              display: 'flex',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: 12,
            }}
          >
            <div>
              <h1 style={{ fontSize: '1.48rem' }}>{selected.name}</h1>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginTop: 4 }}>
                {selected.open_hours} · {'₹'.repeat(selected.price_band)} · Kitchen {selected.id}
              </p>
              {selected.description && (
                <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', marginTop: 6, maxWidth: 620 }}>
                  {selected.description}
                </p>
              )}
            </div>
            <span className="pill pill-accent" style={{ height: 'fit-content', fontSize: '0.88rem', padding: '6px 12px' }}>
              <Star size={14} fill="currentColor" /> {selected.rating.toFixed(1)}
            </span>
          </div>
        </div>

        {/* Menu Search & Dietary Filters */}
        <div
          className="card"
          style={{
            padding: 12,
            display: 'flex',
            flexWrap: 'wrap',
            gap: 8,
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            {[
              { label: 'All Dishes', value: '' },
              { label: 'Veg', value: 'veg' },
              { label: 'Egg', value: 'egg' },
              { label: 'Non-Veg', value: 'nonveg' },
            ].map((opt) => (
              <button
                key={opt.label}
                className={`btn btn-sm btn-pill ${vegFilter === opt.value ? 'btn-accent' : 'btn-ghost'}`}
                onClick={() => setVegFilter(opt.value)}
              >
                {opt.label}
              </button>
            ))}
            <button
              className={`btn btn-sm btn-pill ${jainOnly ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => setJainOnly((v) => !v)}
            >
              Jain Friendly
            </button>
          </div>

          <div style={{ position: 'relative', minWidth: 200, flex: '0 1 260px' }}>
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
              style={{ padding: '7px 12px 7px 34px', fontSize: '0.84rem', borderRadius: 999 }}
              placeholder="Search dishes in menu..."
              value={menuQuery}
              onChange={(e) => setMenuQuery(e.target.value)}
            />
          </div>
        </div>

        {loadingMenu ? (
          <div className="dish-grid">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="card" style={{ padding: 14 }}>
                <div className="skeleton" style={{ height: 74, width: '100%', marginBottom: 10 }} />
                <div className="skeleton" style={{ height: 18, width: '55%' }} />
              </div>
            ))}
          </div>
        ) : menu.length === 0 ? (
          <div className="card" style={{ padding: 28, textAlign: 'center', color: 'var(--text-secondary)' }}>
            No dishes match the selected filters.
          </div>
        ) : (
          <div className="dish-grid">
            {menu.map((dish) => (
              <article key={dish.id} className="card card-lift dish-card">
                <div className="dish-card-top">
                  <div className="dish-thumb-square">
                    <FoodImage
                      src={getDishImage(dish.name, selected.cuisine)}
                      alt={dish.name}
                    />
                  </div>
                  <div style={{ minWidth: 0, flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                      <span className={`diet-dot ${dish.veg_type}`} title={`Verified: ${dish.veg_type}`} />
                      <span className="pill pill-accent" style={{ padding: '2px 7px', fontSize: '0.7rem' }}>
                        <Star size={10} fill="currentColor" /> {dish.rating.toFixed(1)}
                      </span>
                    </div>
                    <h3 style={{ fontSize: '0.94rem', lineHeight: 1.25 }}>{dish.name}</h3>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                      {dish.jain_friendly && (
                        <span className="pill pill-green" style={{ padding: '2px 7px', fontSize: '0.68rem' }}>
                          Jain
                        </span>
                      )}
                      <span className="pill pill-neutral" style={{ padding: '2px 7px', fontSize: '0.68rem' }}>
                        <Flame size={10} /> Spice {dish.spice_level}/5
                      </span>
                      <span className="pill pill-neutral" style={{ padding: '2px 7px', fontSize: '0.68rem' }}>
                        <Clock size={10} /> {dish.prep_minutes}m
                      </span>
                    </div>
                    {dish.allergens.length > 0 && (
                      <div style={{ fontSize: '0.72rem', color: 'var(--nonveg)', fontWeight: 600 }}>
                        Allergens: {dish.allergens.join(', ')}
                      </div>
                    )}
                  </div>
                </div>

                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    paddingTop: 10,
                    borderTop: '1px dashed var(--border-strong)',
                  }}
                >
                  <strong className="price-tag">{formatINR(dish.price)}</strong>
                  <button
                    className="add-round-btn"
                    disabled={!selected.is_open || !dish.is_available || addingDishId === dish.id}
                    onClick={() => handleAddToCart(dish)}
                  >
                    <Plus size={14} />
                    {!selected.is_open
                      ? 'Closed'
                      : !dish.is_available
                        ? 'Unavailable'
                        : addingDishId === dish.id
                          ? 'Adding...'
                          : 'Add'}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div>
        <h1 style={{ fontSize: '1.5rem' }}>Discover Restaurants</h1>
        <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', marginTop: 4 }}>
          Explore partner kitchens with live menu availability, ratings, and verified dietary labels.
        </p>
      </div>

      {/* Filters */}
      <div className="card filter-bar">
        <div style={{ position: 'relative' }}>
          <Search
            size={16}
            style={{
              position: 'absolute',
              left: 12,
              top: '50%',
              transform: 'translateY(-50%)',
              color: 'var(--text-secondary)',
            }}
          />
          <input
            className="input"
            style={{ paddingLeft: 36 }}
            placeholder="Search restaurants or cuisines..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>

        <select className="select" value={city} onChange={(e) => setCity(e.target.value)}>
          <option value="">All Cities</option>
          {CITIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        <select className="select" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
          <option value="">All Cuisines</option>
          {CUISINES.map((c) => (
            <option key={c.name} value={c.name}>
              {c.name}
            </option>
          ))}
        </select>

        <button
          className={`btn btn-sm btn-pill ${openOnly ? 'btn-accent' : 'btn-ghost'}`}
          onClick={() => setOpenOnly((v) => !v)}
        >
          {openOnly ? 'Open Only ✓' : 'Include Closed'}
        </button>
      </div>

      {loading ? (
        <div className="restaurant-grid">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="card" style={{ padding: 14 }}>
              <div className="skeleton" style={{ height: 126, marginBottom: 12 }} />
              <div className="skeleton" style={{ height: 18, width: '70%', marginBottom: 8 }} />
              <div className="skeleton" style={{ height: 14, width: '45%' }} />
            </div>
          ))}
        </div>
      ) : restaurants.length === 0 ? (
        <div className="card" style={{ padding: 32, textAlign: 'center', color: 'var(--text-secondary)' }}>
          No restaurants matched your filters. Try clearing the search query or selecting All Cities.
        </div>
      ) : (
        <div className="restaurant-grid">
          {restaurants.map((r) => {
            const meta = getCuisineMeta(r.cuisine)
            return (
              <article
                key={r.id}
                className="card card-lift restaurant-card"
                style={{ cursor: 'pointer', opacity: r.is_open ? 1 : 0.78 }}
                onClick={() => setSelected(r)}
              >
                <div className="restaurant-cover">
                  <FoodImage src={meta.image} alt={r.name} />
                  <div className="restaurant-cover-badges">
                    <span className="pill" style={{ background: 'rgba(255,255,255,0.96)', color: 'var(--text)' }}>
                      {r.cuisine}
                    </span>
                    <span className={`pill ${r.is_open ? 'pill-green' : 'pill-danger'}`}>
                      {r.is_open ? 'Open' : 'Closed'}
                    </span>
                  </div>
                </div>
                <div className="restaurant-body">
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <h3 style={{ fontSize: '0.98rem' }}>{r.name}</h3>
                    <span className="pill pill-accent">
                      <Star size={11} fill="currentColor" /> {r.rating.toFixed(1)}
                    </span>
                  </div>
                  <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                    {r.city} · {'₹'.repeat(r.price_band)} · {r.id}
                  </p>
                  <div className="restaurant-footer">
                    <span
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: 5,
                        fontSize: '0.76rem',
                        color: 'var(--text-secondary)',
                      }}
                    >
                      <Clock size={12} /> {r.open_hours}
                    </span>
                    <span style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--green-dark)' }}>
                      View Menu →
                    </span>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
