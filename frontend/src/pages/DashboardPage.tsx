import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Clock,
  Flame,
  MapPin,
  Plus,
  Receipt,
  Search,
  ShieldAlert,
  Sparkles,
  Star,
  Store,
  Wallet,
} from 'lucide-react'
import { api } from '../api/client'
import { FoodImage } from '../components/FoodImage'
import {
  extractRestaurantIdFromConflict,
  isDifferentRestaurantError,
  useCartConflict,
} from '../components/ReplaceCartModal'
import type { Cart, Dish, Order, Restaurant, UserProfile } from '../types/api'
import {
  CUISINES,
  formatINR,
  getCuisineMeta,
  getDietLabel,
  getDishImage,
} from '../utils/cuisineVisuals'

interface PopularDishItem {
  dish: Dish
  restaurant: Restaurant
}

interface DashboardPageProps {
  token: string
  profile: UserProfile | null
  activeCity: string
  restaurants: Restaurant[]
  loadingRestaurants: boolean
  cart: Cart | null
  orders: Order[]
  onOpenCuisine: (cuisine: string) => void
  onOpenRestaurant: (restaurant: Restaurant) => void
  onSearchSubmit: (query: string) => void
  onLaunchChatPrompt: (prompt: string) => void
  onCartUpdated: (cart: Cart) => void
  onNavigate: (tab: 'chat' | 'restaurants' | 'orders' | 'profile') => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function DashboardPage({
  token,
  profile,
  activeCity,
  restaurants,
  loadingRestaurants,
  orders,
  onOpenCuisine,
  onOpenRestaurant,
  onSearchSubmit,
  onLaunchChatPrompt,
  onCartUpdated,
  onNavigate,
  notify,
}: DashboardPageProps) {
  const [heroSearch, setHeroSearch] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>('')
  const [popularDishes, setPopularDishes] = useState<PopularDishItem[]>([])
  const [loadingDishes, setLoadingDishes] = useState(false)
  const [addingDishId, setAddingDishId] = useState<string | null>(null)
  const cartConflict = useCartConflict()

  const cityRestaurants = useMemo(() => {
    const inCity = restaurants.filter(
      (r) => !activeCity || r.city.toLowerCase() === activeCity.toLowerCase(),
    )
    return inCity.length ? inCity : restaurants
  }, [restaurants, activeCity])

  const openInCity = useMemo(
    () => cityRestaurants.filter((r) => r.is_open),
    [cityRestaurants],
  )

  const cuisineCounts = useMemo(() => {
    const map = new Map<string, number>()
    for (const r of cityRestaurants) {
      map.set(r.cuisine.toLowerCase(), (map.get(r.cuisine.toLowerCase()) || 0) + 1)
    }
    return map
  }, [cityRestaurants])

  const filteredRestaurants = useMemo(() => {
    const base = selectedCategory
      ? cityRestaurants.filter(
          (r) => r.cuisine.toLowerCase() === selectedCategory.toLowerCase(),
        )
      : cityRestaurants
    // Show open restaurants first, sorted by rating
    return [...base]
      .sort((a, b) => Number(b.is_open) - Number(a.is_open) || b.rating - a.rating)
      .slice(0, 6)
  }, [cityRestaurants, selectedCategory])

  // Load real popular dishes from the top 3 open kitchens in the active city / category
  useEffect(() => {
    const candidates = (selectedCategory
      ? openInCity.filter(
          (r) => r.cuisine.toLowerCase() === selectedCategory.toLowerCase(),
        )
      : openInCity
    )
      .sort((a, b) => b.rating - a.rating)
      .slice(0, 3)

    if (!candidates.length) {
      setPopularDishes([])
      return
    }

    let cancelled = false
    setLoadingDishes(true)
    Promise.all(
      candidates.map((r) =>
        api
          .getRestaurantMenu(r.id, {
            veg_type:
              profile?.diet === 'veg' || profile?.diet === 'jain' ? 'veg' : undefined,
            jain_friendly: profile?.diet === 'jain' ? true : undefined,
          })
          .then((res) =>
            res.items
              .filter((d) => d.is_available)
              .map((dish) => ({ dish, restaurant: r })),
          )
          .catch(() => [] as PopularDishItem[]),
      ),
    )
      .then((groups) => {
        if (cancelled) return
        const combined = groups.flat()
        // Sort by backend rating descending, pick up to 6 diverse dishes
        combined.sort((a, b) => b.dish.rating - a.dish.rating)
        setPopularDishes(combined.slice(0, 6))
      })
      .finally(() => {
        if (!cancelled) setLoadingDishes(false)
      })

    return () => {
      cancelled = true
    }
  }, [openInCity, selectedCategory, profile?.diet])

  const handleHeroSearch = (e: FormEvent) => {
    e.preventDefault()
    onSearchSubmit(heroSearch.trim())
  }

  const handleAddDish = async (item: PopularDishItem) => {
    setAddingDishId(item.dish.id)
    try {
      const updated = await api.addCartItem(token, item.dish.id, 1)
      onCartUpdated(updated)
      notify(`Added ${item.dish.name} to cart`)
    } catch (err) {
      if (isDifferentRestaurantError(err) && cartConflict) {
        cartConflict.requestReplaceCart({
          dishId: item.dish.id,
          dishName: item.dish.name,
          quantity: 1,
          newRestaurantId: item.restaurant.id,
          newRestaurantName: item.restaurant.name,
          currentRestaurantId: extractRestaurantIdFromConflict(err instanceof Error ? err.message : ''),
        })
      } else {
        notify(err instanceof Error ? err.message : 'Could not add dish to cart', 'error')
      }
    } finally {
      setAddingDishId(null)
    }
  }

  const firstName = profile?.full_name?.trim().split(' ')[0]
  const activeOrdersCount = orders.filter(
    (o) => o.status !== 'delivered' && o.status !== 'cancelled',
  ).length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 26 }}>
      {/* B. Welcome Section */}
      <section className="welcome-hero">
        <div className="welcome-copy">
          <div className="hero-prefs-strip">
            <span className="pill pill-accent">
              <MapPin size={12} /> {activeCity || 'All Cities'}
            </span>
            {profile && (
              <span className="pill pill-green">
                Diet: {getDietLabel(profile.diet)}
              </span>
            )}
            {profile?.allergens && profile.allergens.length > 0 && (
              <span className="pill pill-amber">
                <ShieldAlert size={12} /> Avoiding {profile.allergens.length} allergen
                {profile.allergens.length > 1 ? 's' : ''}
              </span>
            )}
          </div>

          <h1 className="welcome-title">
            {firstName ? `Craving something delicious, ${firstName}?` : 'What are you craving today?'}
          </h1>

          <p className="welcome-tagline">
            Order from top-rated kitchens in {activeCity || 'your city'} with verified dietary tags,
            live cart pricing, and personalized AI recommendations.
          </p>

          <form className="hero-search-form" onSubmit={handleHeroSearch}>
            <Search size={18} color="var(--text-secondary)" style={{ flexShrink: 0 }} />
            <input
              className="hero-search-input"
              placeholder="Search restaurants or cuisines..."
              value={heroSearch}
              onChange={(e) => setHeroSearch(e.target.value)}
            />
            <button type="submit" className="btn btn-accent btn-pill btn-sm">
              Search
            </button>
          </form>
        </div>

        <div className="hero-ai-card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div className="hero-ai-icon">
              <Sparkles size={19} />
            </div>
            <div>
              <h3 style={{ fontSize: '0.98rem' }}>Twiggy Genie AI</h3>
              <p style={{ fontSize: '0.75rem', color: 'var(--accent-ink)', fontWeight: 600 }}>
                Smart meal finder
              </p>
            </div>
          </div>
          <p style={{ fontSize: '0.82rem', color: 'var(--text)', lineHeight: 1.45 }}>
            Ask in English or Hinglish to match your{' '}
            <strong>{getDietLabel(profile?.diet)}</strong> diet and{' '}
            <strong>{formatINR(profile?.default_budget ?? 500)}</strong> budget.
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            <button
              className="btn btn-accent btn-sm btn-pill"
              onClick={() =>
                onLaunchChatPrompt(
                  `Recommend top ${getDietLabel(profile?.diet)} dishes in ${activeCity || 'Bengaluru'} under ${formatINR(profile?.default_budget || 500)}`,
                )
              }
            >
              <Sparkles size={13} /> Recommend a Meal
            </button>
            <button
              className="btn btn-ghost btn-sm btn-pill"
              onClick={() => onNavigate('chat')}
            >
              Open Chat
            </button>
          </div>
        </div>
      </section>

      {/* Quick Live Stats Strip */}
      <section className="stats-strip" aria-label="Account and kitchen summary">
        <div className="stat-tile">
          <div
            className="stat-tile-icon"
            style={{ background: 'var(--green-soft)', color: 'var(--green)' }}
          >
            <Store size={19} />
          </div>
          <div>
            <div className="stat-tile-value">{openInCity.length}</div>
            <div className="stat-tile-label">Open in {activeCity || 'India'}</div>
          </div>
        </div>

        <div className="stat-tile">
          <div
            className="stat-tile-icon"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent-ink)' }}
          >
            <Wallet size={19} />
          </div>
          <div>
            <div className="stat-tile-value">{formatINR(profile?.default_budget ?? 500)}</div>
            <div className="stat-tile-label">Default budget</div>
          </div>
        </div>

        <div className="stat-tile">
          <div
            className="stat-tile-icon"
            style={{ background: 'var(--bg-warm)', color: 'var(--text)' }}
          >
            <ShieldAlert size={19} />
          </div>
          <div>
            <div className="stat-tile-value">{getDietLabel(profile?.diet)}</div>
            <div className="stat-tile-label">
              {profile?.allergens?.length
                ? `${profile.allergens.length} allergen filter${profile.allergens.length > 1 ? 's' : ''}`
                : 'No allergen exclusions'}
            </div>
          </div>
        </div>

        <div
          className="stat-tile"
          style={{ cursor: 'pointer' }}
          onClick={() => onNavigate('orders')}
        >
          <div
            className="stat-tile-icon"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent-strong)' }}
          >
            <Receipt size={19} />
          </div>
          <div>
            <div className="stat-tile-value">{orders.length}</div>
            <div className="stat-tile-label">
              {activeOrdersCount > 0 ? `${activeOrdersCount} active` : 'Total orders'}
            </div>
          </div>
        </div>
      </section>

      {/* C. Food Categories (real backend cuisines) */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="section-head">
          <div>
            <h2 className="section-title">Explore Categories</h2>
            <p className="section-sub">
              Tap a cuisine to filter dishes and kitchens live
            </p>
          </div>
          {selectedCategory && (
            <button
              className="btn btn-ghost btn-sm btn-pill"
              onClick={() => setSelectedCategory('')}
            >
              Show all categories
            </button>
          )}
        </div>

        <div className="category-strip">
          {CUISINES.map((c) => {
            const count = cuisineCounts.get(c.name.toLowerCase()) || 0
            const isSelected = selectedCategory.toLowerCase() === c.name.toLowerCase()
            return (
              <button
                key={c.name}
                type="button"
                className={`category-card ${isSelected ? 'selected' : ''}`}
                onClick={() =>
                  setSelectedCategory((prev) =>
                    prev.toLowerCase() === c.name.toLowerCase() ? '' : c.name,
                  )
                }
              >
                <div className="category-thumb">
                  <FoodImage src={c.image} alt={c.name} />
                </div>
                <div style={{ minWidth: 0 }}>
                  <div className="category-name">{c.name}</div>
                  <div className="category-meta">
                    {count > 0 ? `${count} kitchen${count > 1 ? 's' : ''}` : c.tagline}
                  </div>
                </div>
              </button>
            )
          })}
        </div>
      </section>

      {/* D. Popular Dishes (Live from backend restaurant menus) */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="section-head">
          <div>
            <h2 className="section-title">
              Popular Dishes{selectedCategory ? ` · ${selectedCategory}` : ''}
            </h2>
            <p className="section-sub">
              Live picks from top-rated open kitchens in {activeCity || 'your area'}
              {profile?.diet === 'veg' || profile?.diet === 'jain'
                ? ` · Filtered for ${getDietLabel(profile.diet)}`
                : ''}
            </p>
          </div>
          <button
            className="btn btn-subtle btn-sm btn-pill"
            onClick={() =>
              selectedCategory
                ? onOpenCuisine(selectedCategory)
                : onNavigate('restaurants')
            }
          >
            Explore full menus <ArrowRight size={14} />
          </button>
        </div>

        {loadingDishes || loadingRestaurants ? (
          <div className="popular-dish-grid">
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <div key={n} className="popular-dish-card">
                <div
                  className="skeleton"
                  style={{ width: 108, height: 108, borderRadius: '50%' }}
                />
                <div className="skeleton" style={{ height: 16, width: '75%' }} />
                <div className="skeleton" style={{ height: 12, width: '50%' }} />
                <div className="skeleton" style={{ height: 28, width: '100%', marginTop: 6 }} />
              </div>
            ))}
          </div>
        ) : popularDishes.length === 0 ? (
          <div className="card" style={{ padding: 28, textAlign: 'center', color: 'var(--text-secondary)' }}>
            No matching dishes found for this category in {activeCity || 'your city'}. Try selecting another cuisine or opening all restaurants.
          </div>
        ) : (
          <div className="popular-dish-grid">
            {popularDishes.map(({ dish, restaurant }) => (
              <article key={dish.id} className="popular-dish-card">
                <div className="popular-dish-top-meta">
                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <span
                      className={`diet-dot ${dish.veg_type}`}
                      title={`Verified dietary type: ${dish.veg_type}`}
                    />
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
                    src={getDishImage(dish.name, restaurant.cuisine)}
                    alt={dish.name}
                    className="dish-circle-img"
                  />
                </div>

                <div style={{ width: '100%', minWidth: 0 }}>
                  <h3 className="popular-dish-name">{dish.name}</h3>
                  <div
                    className="popular-dish-restaurant"
                    title={restaurant.name}
                  >
                    {restaurant.name}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', justifyContent: 'center' }}>
                  <span className="pill pill-neutral" style={{ fontSize: '0.7rem' }}>
                    <Clock size={10} /> {dish.prep_minutes} min
                  </span>
                  <span className="pill pill-neutral" style={{ fontSize: '0.7rem' }}>
                    <Flame size={10} /> Spice {dish.spice_level}/5
                  </span>
                </div>

                {dish.allergens.length > 0 && (
                  <div style={{ fontSize: '0.7rem', color: 'var(--nonveg)', fontWeight: 600 }}>
                    Contains: {dish.allergens.join(', ')}
                  </div>
                )}

                <div className="popular-dish-footer">
                  <span className="price-tag">{formatINR(dish.price)}</span>
                  <button
                    className="add-round-btn"
                    disabled={
                      !restaurant.is_open || !dish.is_available || addingDishId === dish.id
                    }
                    onClick={() => handleAddDish({ dish, restaurant })}
                    aria-label={`Add ${dish.name} to cart`}
                  >
                    <Plus size={14} />
                    {addingDishId === dish.id ? 'Adding...' : 'Add'}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* E. Restaurants Section */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="section-head">
          <div>
            <h2 className="section-title">
              Restaurants in {activeCity || 'All Cities'}
              {selectedCategory ? ` · ${selectedCategory}` : ''}
            </h2>
            <p className="section-sub">
              Showing {filteredRestaurants.length} of {cityRestaurants.length} real partner kitchens
            </p>
          </div>
          <button
            className="btn btn-ghost btn-sm btn-pill"
            onClick={() =>
              selectedCategory
                ? onOpenCuisine(selectedCategory)
                : onNavigate('restaurants')
            }
          >
            View all kitchens <ArrowRight size={14} />
          </button>
        </div>

        {loadingRestaurants ? (
          <div className="restaurant-grid">
            {[1, 2, 3].map((n) => (
              <div key={n} className="card" style={{ padding: 14 }}>
                <div className="skeleton" style={{ height: 130, marginBottom: 12 }} />
                <div className="skeleton" style={{ height: 18, width: '70%', marginBottom: 8 }} />
                <div className="skeleton" style={{ height: 14, width: '45%' }} />
              </div>
            ))}
          </div>
        ) : filteredRestaurants.length === 0 ? (
          <div className="card" style={{ padding: 28, textAlign: 'center', color: 'var(--text-secondary)' }}>
            No kitchens found for this filter.
          </div>
        ) : (
          <div className="restaurant-grid">
            {filteredRestaurants.map((r) => {
              const meta = getCuisineMeta(r.cuisine)
              return (
                <article
                  key={r.id}
                  className="card card-lift restaurant-card"
                  style={{ cursor: 'pointer', opacity: r.is_open ? 1 : 0.8 }}
                  onClick={() => onOpenRestaurant(r)}
                >
                  <div className="restaurant-cover">
                    <FoodImage src={meta.image} alt={r.name} />
                    <div className="restaurant-cover-badges">
                      <span
                        className="pill"
                        style={{ background: 'rgba(255,255,255,0.96)', color: 'var(--text)' }}
                      >
                        {r.cuisine}
                      </span>
                      <span className={`pill ${r.is_open ? 'pill-green' : 'pill-danger'}`}>
                        {r.is_open ? 'Open' : 'Closed'}
                      </span>
                    </div>
                  </div>
                  <div className="restaurant-body">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                      <h3 style={{ fontSize: '1rem', lineHeight: 1.25 }}>{r.name}</h3>
                      <span className="pill pill-accent">
                        <Star size={11} fill="currentColor" /> {r.rating.toFixed(1)}
                      </span>
                    </div>
                    <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                      {r.city} · {'₹'.repeat(r.price_band)}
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
                      <span
                        style={{
                          fontSize: '0.8rem',
                          fontWeight: 700,
                          color: 'var(--green-dark)',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 3,
                        }}
                      >
                        View Menu <ArrowRight size={13} />
                      </span>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
