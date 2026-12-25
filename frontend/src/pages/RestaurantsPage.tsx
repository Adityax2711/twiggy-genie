import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  Clock,
  Flame,
  Plus,
  Search,
  Star,
} from 'lucide-react'
import { api } from '../api/client'
import type { Cart, Dish, Restaurant } from '../types/api'
import { CITIES, CUISINES, formatINR, getCuisineMeta } from '../utils/cuisineVisuals'

interface RestaurantsPageProps {
  token: string
  defaultCity: string
  initialCuisine: string | null
  initialRestaurant: Restaurant | null
  onClearInitialSelection: () => void
  onCartUpdated: (cart: Cart) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function RestaurantsPage({
  token,
  defaultCity,
  initialCuisine,
  initialRestaurant,
  onClearInitialSelection,
  onCartUpdated,
  notify,
}: RestaurantsPageProps) {
  const [city, setCity] = useState(defaultCity || '')
  const [cuisine, setCuisine] = useState(initialCuisine || '')
  const [query, setQuery] = useState('')
  const [openOnly, setOpenOnly] = useState(true)
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [loading, setLoading] = useState(true)

  const [selected, setSelected] = useState<Restaurant | null>(initialRestaurant)
  const [menu, setMenu] = useState<Dish[]>([])
  const [loadingMenu, setLoadingMenu] = useState(false)
  const [vegFilter, setVegFilter] = useState('')
  const [jainOnly, setJainOnly] = useState(false)
  const [addingDishId, setAddingDishId] = useState<string | null>(null)

  useEffect(() => {
    if (initialCuisine !== null) {
      setCuisine(initialCuisine)
      setSelected(null)
      onClearInitialSelection()
    }
  }, [initialCuisine])

  useEffect(() => {
    if (initialRestaurant !== null) {
      setSelected(initialRestaurant)
      onClearInitialSelection()
    }
  }, [initialRestaurant])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    api
      .listRestaurants({
        city: city || undefined,
        cuisine: cuisine || undefined,
        is_open: openOnly ? true : undefined,
        q: query.trim() || undefined,
        limit: 120,
      })
      .then((res) => {
        if (!cancelled) setRestaurants(res.items)
      })
      .catch((err) => {
        if (!cancelled) notify(err instanceof Error ? err.message : 'Failed to load restaurants', 'error')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [city, cuisine, openOnly, query])

  useEffect(() => {
    if (!selected) return
    let cancelled = false
    setLoadingMenu(true)
    api
      .getRestaurantMenu(selected.id, {
        veg_type: vegFilter || undefined,
        jain_friendly: jainOnly || undefined,
      })
      .then((res) => {
        if (!cancelled) setMenu(res.items)
      })
      .catch((err) => {
        if (!cancelled) notify(err instanceof Error ? err.message : 'Failed to load menu', 'error')
      })
      .finally(() => {
        if (!cancelled) setLoadingMenu(false)
      })
    return () => {
      cancelled = true
    }
  }, [selected?.id, vegFilter, jainOnly])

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
            className="btn btn-ghost btn-sm"
            onClick={() => {
              setSelected(null)
              setVegFilter('')
              setJainOnly(false)
            }}
          >
            <ArrowLeft size={15} /> All Restaurants
          </button>
        </div>

        <div className="card" style={{ overflow: 'hidden' }}>
          <div style={{ height: 165, position: 'relative' }}>
            <img
              src={meta.image}
              alt={selected.name}
              style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
            />
            <div className="restaurant-cover-badges">
              <span className="pill" style={{ background: 'var(--white)', color: 'var(--olive)' }}>
                {meta.emoji} {selected.cuisine} · {selected.city}
              </span>
              <span className={`pill ${selected.is_open ? 'pill-sage' : 'pill-danger'}`}>
                {selected.is_open ? 'Open Now' : 'Currently Closed'}
              </span>
            </div>
          </div>
          <div style={{ padding: '18px 20px', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
            <div>
              <h1 style={{ fontSize: '1.45rem' }}>{selected.name}</h1>
              <p style={{ fontSize: '0.86rem', color: 'var(--olive-muted)', marginTop: 4 }}>
                {selected.open_hours} · {'₹'.repeat(selected.price_band)} · ID: {selected.id}
              </p>
            </div>
            <span className="pill pill-butter" style={{ height: 'fit-content', fontSize: '0.86rem' }}>
              <Star size={14} fill="currentColor" /> {selected.rating.toFixed(1)}
            </span>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
          {[
            { label: 'All Dishes', value: '' },
            { label: 'Veg', value: 'veg' },
            { label: 'Egg', value: 'egg' },
            { label: 'Non-Veg', value: 'nonveg' },
          ].map((opt) => (
            <button
              key={opt.label}
              className={`btn btn-sm ${vegFilter === opt.value ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => setVegFilter(opt.value)}
            >
              {opt.label}
            </button>
          ))}
          <button
            className={`btn btn-sm ${jainOnly ? 'btn-coral' : 'btn-ghost'}`}
            onClick={() => setJainOnly((v) => !v)}
          >
            Jain Friendly Only
          </button>
        </div>

        {loadingMenu ? (
          <div className="dish-grid">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="card" style={{ padding: 16 }}>
                <div className="skeleton" style={{ height: 18, width: '65%', marginBottom: 10 }} />
                <div className="skeleton" style={{ height: 14, width: '40%' }} />
              </div>
            ))}
          </div>
        ) : menu.length === 0 ? (
          <div className="card" style={{ padding: 28, textAlign: 'center', color: 'var(--olive-muted)' }}>
            No dishes match the selected dietary filters.
          </div>
        ) : (
          <div className="dish-grid">
            {menu.map((dish) => {
              const dotColor =
                dish.veg_type === 'veg'
                  ? '#4F8A5B'
                  : dish.veg_type === 'egg'
                    ? '#C58B16'
                    : '#C2573E'
              return (
                <div key={dish.id} className="card card-lift dish-card">
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span className="diet-dot" style={{ color: dotColor }} title={dish.veg_type} />
                        <h3 style={{ fontSize: '0.96rem' }}>{dish.name}</h3>
                      </div>
                      <span className="pill pill-butter">
                        <Star size={11} fill="currentColor" /> {dish.rating.toFixed(1)}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      {dish.jain_friendly && <span className="pill pill-sage">Jain Friendly</span>}
                      <span className="pill pill-coral">
                        <Flame size={11} /> Spice {dish.spice_level}/5
                      </span>
                      <span className="pill" style={{ background: 'var(--ivory)', color: 'var(--olive-muted)' }}>
                        <Clock size={11} /> {dish.prep_minutes}m
                      </span>
                    </div>

                    {dish.allergens.length > 0 && (
                      <div style={{ fontSize: '0.74rem', color: '#B24B34' }}>
                        Allergens: {dish.allergens.join(', ')}
                      </div>
                    )}
                  </div>

                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      paddingTop: 10,
                      borderTop: '1px solid var(--border)',
                    }}
                  >
                    <strong style={{ fontSize: '1.05rem', fontFamily: 'var(--font-display)' }}>
                      {formatINR(dish.price)}
                    </strong>
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={!selected.is_open || !dish.is_available || addingDishId === dish.id}
                      onClick={() => handleAddToCart(dish)}
                    >
                      <Plus size={14} />
                      {!selected.is_open
                        ? 'Closed'
                        : !dish.is_available
                          ? 'Out of Stock'
                          : addingDishId === dish.id
                            ? 'Adding...'
                            : 'Add'}
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div>
        <h1 style={{ fontSize: '1.45rem' }}>Discover Restaurants</h1>
        <p style={{ fontSize: '0.88rem', color: 'var(--olive-muted)', marginTop: 4 }}>
          Explore all 120 kitchens across 6 cities with live menu availability and dietary labels.
        </p>
      </div>

      {/* Filters */}
      <div
        className="card"
        style={{
          padding: 14,
          display: 'grid',
          gridTemplateColumns: 'minmax(180px, 1.5fr) 150px 160px auto',
          gap: 10,
          alignItems: 'center',
        }}
      >
        <div style={{ position: 'relative' }}>
          <Search
            size={16}
            style={{
              position: 'absolute',
              left: 12,
              top: '50%',
              transform: 'translateY(-50%)',
              color: 'var(--olive-subtle)',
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
          className={`btn btn-sm ${openOnly ? 'btn-primary' : 'btn-ghost'}`}
          onClick={() => setOpenOnly((v) => !v)}
        >
          {openOnly ? 'Open Only ✓' : 'Include Closed'}
        </button>
      </div>

      {loading ? (
        <div className="restaurant-grid">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="card" style={{ padding: 14 }}>
              <div className="skeleton" style={{ height: 118, marginBottom: 12 }} />
              <div className="skeleton" style={{ height: 18, width: '70%', marginBottom: 8 }} />
              <div className="skeleton" style={{ height: 14, width: '45%' }} />
            </div>
          ))}
        </div>
      ) : restaurants.length === 0 ? (
        <div className="card" style={{ padding: 32, textAlign: 'center', color: 'var(--olive-muted)' }}>
          No restaurants matched your filters. Try clearing the search query or selecting All Cities.
        </div>
      ) : (
        <div className="restaurant-grid">
          {restaurants.map((r) => {
            const meta = getCuisineMeta(r.cuisine)
            return (
              <div
                key={r.id}
                className="card card-lift restaurant-card"
                style={{ cursor: 'pointer', opacity: r.is_open ? 1 : 0.78 }}
                onClick={() => setSelected(r)}
              >
                <div className="restaurant-cover">
                  <img src={meta.image} alt={r.name} loading="lazy" />
                  <div className="restaurant-cover-badges">
                    <span className="pill" style={{ background: 'var(--white)', color: 'var(--olive)' }}>
                      {meta.emoji} {r.cuisine}
                    </span>
                    <span className={`pill ${r.is_open ? 'pill-sage' : 'pill-danger'}`}>
                      {r.is_open ? 'Open' : 'Closed'}
                    </span>
                  </div>
                </div>
                <div className="restaurant-body">
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <h3 style={{ fontSize: '0.98rem' }}>{r.name}</h3>
                    <span className="pill pill-butter">
                      <Star size={12} fill="currentColor" /> {r.rating.toFixed(1)}
                    </span>
                  </div>
                  <p style={{ fontSize: '0.8rem', color: 'var(--olive-muted)' }}>
                    {r.city} · {'₹'.repeat(r.price_band)} · {r.id}
                  </p>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: '0.76rem',
                      color: 'var(--olive-subtle)',
                      marginTop: 'auto',
                    }}
                  >
                    <Clock size={12} /> {r.open_hours}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
