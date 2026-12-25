import {
  ArrowRight,
  Clock,
  MapPin,
  Receipt,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  Wallet,
} from 'lucide-react'
import type { Cart, Order, Restaurant, UserProfile } from '../types/api'
import { CUISINES, formatINR, getCuisineMeta } from '../utils/cuisineVisuals'

interface DashboardPageProps {
  profile: UserProfile | null
  restaurants: Restaurant[]
  loadingRestaurants: boolean
  cart: Cart | null
  orders: Order[]
  onOpenCuisine: (cuisine: string) => void
  onOpenRestaurant: (restaurant: Restaurant) => void
  onLaunchChatPrompt: (prompt: string) => void
  onNavigate: (tab: 'chat' | 'restaurants' | 'orders' | 'profile') => void
}

export function DashboardPage({
  profile,
  restaurants,
  loadingRestaurants,
  cart,
  orders,
  onOpenCuisine,
  onOpenRestaurant,
  onLaunchChatPrompt,
  onNavigate,
}: DashboardPageProps) {
  const city = profile?.city || 'Bengaluru'
  const openInCity = restaurants.filter(
    (r) => r.city.toLowerCase() === city.toLowerCase() && r.is_open,
  )
  const featured = (openInCity.length ? openInCity : restaurants.filter((r) => r.is_open)).slice(
    0,
    6,
  )

  const quickPrompts = [
    `Find top ${profile?.diet || 'veg'} restaurants in ${city}`,
    `Suggest dishes under ${formatINR(profile?.default_budget || 500)}`,
    'Show my cart and preview order total',
    'Track my latest order',
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
      {/* Hero Greeting Banner */}
      <section className="hero-banner">
        <div className="hero-content">
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <span className="pill pill-sage">
              <MapPin size={12} /> {city}
            </span>
            {profile && (
              <span className="pill pill-butter">
                Diet: {profile.diet.toUpperCase()}
              </span>
            )}
            <span className="pill pill-lavender">
              <Sparkles size={12} /> Gemini AI + Live MCP Ready
            </span>
          </div>
          <h1 style={{ fontSize: '1.65rem', marginTop: 4 }}>
            Good to see you{profile?.full_name ? `, ${profile.full_name.split(' ')[0]}` : ''}! What are you craving?
          </h1>
          <p style={{ color: 'var(--olive-muted)', fontSize: '0.92rem', maxWidth: 560 }}>
            Discover open kitchens in {city} or chat with Twiggy Genie to filter by your diet,
            allergens, and budget automatically.
          </p>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 6 }}>
            <button className="btn btn-primary" onClick={() => onNavigate('chat')}>
              <Sparkles size={16} /> Chat with Genie AI
            </button>
            <button className="btn btn-ghost" onClick={() => onNavigate('restaurants')}>
              Browse Restaurants <ArrowRight size={15} />
            </button>
          </div>
        </div>
      </section>

      {/* Colourful Stats Widgets */}
      <section className="stats-grid">
        <div className="stat-card">
          <div
            className="stat-icon"
            style={{ background: 'var(--coral-soft)', color: 'var(--coral)' }}
          >
            <Store size={19} />
          </div>
          <div>
            <div className="stat-value">{openInCity.length}</div>
            <div className="stat-label">Open kitchens in {city}</div>
          </div>
        </div>

        <div className="stat-card">
          <div
            className="stat-icon"
            style={{ background: 'var(--butter-soft)', color: '#8A6912' }}
          >
            <Wallet size={19} />
          </div>
          <div>
            <div className="stat-value">{formatINR(profile?.default_budget ?? 500)}</div>
            <div className="stat-label">Your default meal budget</div>
          </div>
        </div>

        <div className="stat-card">
          <div
            className="stat-icon"
            style={{ background: 'var(--sage-soft)', color: 'var(--sage-dark)' }}
          >
            <ShoppingBag size={19} />
          </div>
          <div>
            <div className="stat-value">{formatINR(cart?.subtotal ?? 0)}</div>
            <div className="stat-label">{cart?.item_count ?? 0} items in live cart</div>
          </div>
        </div>

        <div className="stat-card">
          <div
            className="stat-icon"
            style={{ background: 'var(--lavender-soft)', color: 'var(--lavender-deep)' }}
          >
            <Receipt size={19} />
          </div>
          <div>
            <div className="stat-value">{orders.length}</div>
            <div className="stat-label">Orders placed</div>
          </div>
        </div>
      </section>

      {/* Quick Genie AI Prompt Bar */}
      <section
        className="card"
        style={{
          padding: '16px 18px',
          background: 'var(--lavender-soft)',
          borderColor: 'rgba(201, 185, 232, 0.7)',
          display: 'flex',
          flexDirection: 'column',
          gap: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Sparkles size={16} color="var(--lavender-deep)" />
          <h3 style={{ fontSize: '0.96rem' }}>Ask Twiggy Genie</h3>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {quickPrompts.map((p) => (
            <button
              key={p}
              className="prompt-chip"
              style={{ background: 'var(--white)' }}
              onClick={() => onLaunchChatPrompt(p)}
            >
              {p}
            </button>
          ))}
        </div>
      </section>

      {/* Colourful Cuisine Categories */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2 style={{ fontSize: '1.15rem' }}>Explore by Cuisine</h2>
          <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('restaurants')}>
            See all
          </button>
        </div>
        <div className="cuisine-grid">
          {CUISINES.map((c) => (
            <button
              key={c.name}
              className="cuisine-card"
              onClick={() => onOpenCuisine(c.name)}
            >
              <div className="cuisine-emoji" style={{ background: c.bg }}>
                {c.emoji}
              </div>
              <div>
                <div style={{ fontWeight: 700, fontSize: '0.9rem' }}>{c.name}</div>
                <div style={{ fontSize: '0.76rem', color: 'var(--olive-muted)' }}>
                  Explore menus
                </div>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* Featured Open Restaurants */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2 style={{ fontSize: '1.15rem' }}>Popular Open Kitchens in {city}</h2>
          <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('restaurants')}>
            View all {restaurants.length}
          </button>
        </div>

        {loadingRestaurants ? (
          <div className="restaurant-grid">
            {[1, 2, 3].map((n) => (
              <div key={n} className="card" style={{ padding: 14 }}>
                <div className="skeleton" style={{ height: 118, marginBottom: 12 }} />
                <div className="skeleton" style={{ height: 18, width: '70%', marginBottom: 8 }} />
                <div className="skeleton" style={{ height: 14, width: '45%' }} />
              </div>
            ))}
          </div>
        ) : (
          <div className="restaurant-grid">
            {featured.map((r) => {
              const meta = getCuisineMeta(r.cuisine)
              return (
                <div
                  key={r.id}
                  className="card card-lift restaurant-card"
                  style={{ cursor: 'pointer' }}
                  onClick={() => onOpenRestaurant(r)}
                >
                  <div className="restaurant-cover">
                    <img src={meta.image} alt={r.name} loading="lazy" />
                    <div className="restaurant-cover-badges">
                      <span className="pill" style={{ background: 'var(--white)', color: 'var(--olive)' }}>
                        {meta.emoji} {r.cuisine}
                      </span>
                      <span className="pill pill-sage">Open</span>
                    </div>
                  </div>
                  <div className="restaurant-body">
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <h3 style={{ fontSize: '1rem' }}>{r.name}</h3>
                      <span className="pill pill-butter">
                        <Star size={12} fill="currentColor" /> {r.rating.toFixed(1)}
                      </span>
                    </div>
                    <p style={{ fontSize: '0.8rem', color: 'var(--olive-muted)' }}>
                      {r.city} · {'₹'.repeat(r.price_band)}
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
      </section>
    </div>
  )
}
