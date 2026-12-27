import { Suspense, lazy, useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  BarChart3,
  Compass,
  HeartHandshake,
  Home,
  MapPin,
  Package,
  Scale,
  Search,
  ShoppingBag,
  Sparkles,
  User as UserIcon,
  UtensilsCrossed,
} from 'lucide-react'
import { api, setUnauthorizedHandler } from './api/client'
import { CartPanel } from './components/CartPanel'
import { GenieAssistantDrawer } from './components/GenieAssistantDrawer'
import { ToastHost, type ToastItem } from './components/ToastHost'
import { AuthPage } from './pages/AuthPage'
import { DashboardPage } from './pages/DashboardPage'
import { RestaurantsPage } from './pages/RestaurantsPage'
import type { Cart, Order, Restaurant, User, UserProfile } from './types/api'
import { CITIES } from './utils/cuisineVisuals'

// Stage C: Route-level code splitting for secondary tabs
const ChatPage = lazy(() => import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })))
const ComparisonPage = lazy(() =>
  import('./pages/ComparisonPage').then((m) => ({ default: m.ComparisonPage })),
)
const OrdersPage = lazy(() => import('./pages/OrdersPage').then((m) => ({ default: m.OrdersPage })))
const ProfilePage = lazy(() =>
  import('./pages/ProfilePage').then((m) => ({ default: m.ProfilePage })),
)
const RecommendationsPage = lazy(() =>
  import('./pages/RecommendationsPage').then((m) => ({ default: m.RecommendationsPage })),
)
const SpendingDashboardPage = lazy(() =>
  import('./pages/SpendingDashboardPage').then((m) => ({ default: m.SpendingDashboardPage })),
)

function TabFallback() {
  return (
    <div className="card" style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div className="skeleton" style={{ height: 24, width: '35%', borderRadius: 8 }} />
      <div className="skeleton" style={{ height: 14, width: '58%', borderRadius: 6 }} />
      <div className="skeleton" style={{ height: 140, width: '100%', borderRadius: 14 }} />
    </div>
  )
}

type TabKey =
  | 'dashboard'
  | 'restaurants'
  | 'recommendations'
  | 'compare'
  | 'spending'
  | 'orders'
  | 'chat'
  | 'profile'

const TOKEN_STORAGE_KEY = 'twiggy_genie_token'

export function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY),
  )
  const [tab, setTab] = useState<TabKey>('dashboard')
  const [user, setUser] = useState<User | null>(null)
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [activeCity, setActiveCity] = useState<string>('Bengaluru')
  const [cart, setCart] = useState<Cart | null>(null)
  const [orders, setOrders] = useState<Order[]>([])
  const [loadingOrders, setLoadingOrders] = useState(false)
  const [ordersError, setOrdersError] = useState<string | null>(null)
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [loadingRestaurants, setLoadingRestaurants] = useState(false)

  const [globalSearch, setGlobalSearch] = useState('')
  const [selectedCuisine, setSelectedCuisine] = useState<string | null>(null)
  const [selectedQuery, setSelectedQuery] = useState<string | null>(null)
  const [selectedRestaurant, setSelectedRestaurant] = useState<Restaurant | null>(null)
  const [compareQuery, setCompareQuery] = useState<string | null>(null)
  const [pendingChatPrompt, setPendingChatPrompt] = useState<string | null>(null)

  const [cartDrawerOpen, setCartDrawerOpen] = useState(false)
  const [assistantOpen, setAssistantOpen] = useState(false)
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const skipInitialHydrateRef = useRef(false)
  const loggingOutRef = useRef(false)

  const notify = useCallback((message: string, type: 'success' | 'error' = 'success') => {
    const id = Date.now() + Math.random()
    setToasts((prev) => [...prev, { id, message, type }])
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, 3400)
  }, [])

  const handleLogout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    skipInitialHydrateRef.current = false
    setToken(null)
    setUser(null)
    setProfile(null)
    setCart(null)
    setOrders([])
    setOrdersError(null)
    setLoadingOrders(false)
    setAssistantOpen(false)
    setCartDrawerOpen(false)
  }, [])

  // Global 401 handler: cleanly logs out once on any mid-session expired token
  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (loggingOutRef.current) return
      loggingOutRef.current = true
      handleLogout()
      notify('Session expired. Please sign in again.', 'error')
      window.setTimeout(() => {
        loggingOutRef.current = false
      }, 600)
    })
    return () => setUnauthorizedHandler(null)
  }, [handleLogout, notify])

  const refreshCartAndOrders = useCallback(async () => {
    if (!token) return
    setLoadingOrders(true)
    setOrdersError(null)
    const [cartRes, ordersRes] = await Promise.allSettled([
      api.getCart(token),
      api.listOrders(token),
    ])
    if (cartRes.status === 'fulfilled') {
      setCart(cartRes.value)
    }
    if (ordersRes.status === 'fulfilled') {
      setOrders(ordersRes.value.items)
    } else {
      setOrdersError(
        ordersRes.reason instanceof Error
          ? ordersRes.reason.message
          : 'Could not load order history. Please try again.',
      )
    }
    setLoadingOrders(false)
  }, [token])

  useEffect(() => {
    if (!token) return
    let cancelled = false

    // Fast path right after Create Guest Profile: user, profile, empty cart & orders
    // are already known — only fetch the restaurant catalog in the background!
    if (skipInitialHydrateRef.current) {
      skipInitialHydrateRef.current = false
      if (restaurants.length === 0) {
        setLoadingRestaurants(true)
        api
          .listRestaurants({ limit: 120 })
          .then((r) => {
            if (!cancelled) setRestaurants(r.items)
          })
          .catch(() => {
            // non-fatal; Dashboard will retry when needed
          })
          .finally(() => {
            if (!cancelled) setLoadingRestaurants(false)
          })
      }
      return () => {
        cancelled = true
      }
    }

    setLoadingRestaurants(true)
    setLoadingOrders(true)
    setOrdersError(null)
    Promise.all([
      api.me(token),
      api.getProfile(token),
      api.getCart(token),
      api.listOrders(token),
      api.listRestaurants({ limit: 120 }),
    ])
      .then(([u, p, c, o, r]) => {
        if (cancelled) return
        setUser(u)
        setProfile(p)
        setActiveCity(p.city || 'Bengaluru')
        setCart(c)
        setOrders(o.items)
        setRestaurants(r.items)
      })
      .catch(() => {
        if (!cancelled) {
          handleLogout()
          notify('Session expired. Please sign in again.', 'error')
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingRestaurants(false)
          setLoadingOrders(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [token, handleLogout, notify])

  const handleAuthenticated = (
    newToken: string,
    bootstrap?: { user: User; profile: UserProfile; isNewGuest?: boolean },
  ) => {
    if (bootstrap?.isNewGuest) {
      skipInitialHydrateRef.current = true
      setUser(bootstrap.user)
      setProfile(bootstrap.profile)
      setActiveCity(bootstrap.profile.city || 'Bengaluru')
      setCart({
        id: null,
        user_id: bootstrap.user.id,
        restaurant_id: null,
        restaurant_name: null,
        restaurant_is_open: null,
        items: [],
        item_count: 0,
        subtotal: 0,
        estimated_delivery_fee: 0,
        estimated_tax: 0,
        estimated_total: 0,
        updated_at: null,
      })
      setOrders([])
      setOrdersError(null)
      setLoadingOrders(false)
    }
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken)
    setToken(newToken)
    setTab('dashboard')
  }

  const handleGlobalSearchSubmit = (e: FormEvent) => {
    e.preventDefault()
    setSelectedCuisine(null)
    setSelectedRestaurant(null)
    setSelectedQuery(globalSearch.trim())
    setTab('restaurants')
  }

  const openSearchFromDashboard = (query: string) => {
    setGlobalSearch(query)
    setSelectedCuisine(null)
    setSelectedRestaurant(null)
    setSelectedQuery(query)
    setTab('restaurants')
  }

  const handleViewMenuById = useCallback(
    (restaurantId: string) => {
      const found = restaurants.find((r) => r.id === restaurantId)
      if (found) {
        setSelectedRestaurant(found)
        setSelectedCuisine(null)
        setSelectedQuery(null)
        setTab('restaurants')
      } else {
        setSelectedQuery(restaurantId)
        setTab('restaurants')
      }
    },
    [restaurants],
  )

  const handleCompareByQuery = useCallback((dishQuery: string) => {
    setCompareQuery(dishQuery)
    setTab('compare')
  }, [])

  if (!token) {
    return (
      <>
        <AuthPage onAuthenticated={handleAuthenticated} notify={notify} />
        <ToastHost toasts={toasts} />
      </>
    )
  }

  const initials = (profile?.full_name || user?.email || 'TG').slice(0, 2).toUpperCase()
  const activeOrdersCount = orders.filter(
    (o) => o.status !== 'delivered' && o.status !== 'cancelled',
  ).length

  return (
    <>
      <div
        className={`drawer-backdrop ${cartDrawerOpen ? 'open' : ''}`}
        onClick={() => setCartDrawerOpen(false)}
      />

      <div className="app-shell">
        <div className="app-main-column">
          {/* Top Navigation Bar */}
          <header className="topbar">
            <button
              className="brand-btn"
              onClick={() => setTab('dashboard')}
              aria-label="Go to Twiggy Genie home"
            >
              <div className="brand-mark">
                <UtensilsCrossed size={20} />
              </div>
              <div>
                <div className="brand-title">Twiggy Genie</div>
                <div className="brand-subtitle">Fresh AI Food Ordering</div>
              </div>
            </button>

            <div className="location-picker" title="Select city">
              <MapPin size={15} color="var(--accent-strong)" />
              <select
                className="location-select"
                aria-label="Delivery city"
                value={activeCity}
                onChange={(e) => setActiveCity(e.target.value)}
              >
                <option value="">All Cities</option>
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <form className="topbar-search" onSubmit={handleGlobalSearchSubmit}>
              <Search size={15} className="topbar-search-icon" />
              <input
                className="topbar-search-input"
                placeholder="Search restaurants or cuisines..."
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
              />
            </form>

            <nav className="topbar-nav" aria-label="Primary navigation">
              <button
                className={`top-nav-link ${tab === 'dashboard' ? 'active' : ''}`}
                onClick={() => setTab('dashboard')}
              >
                <Home size={15} /> Discover
              </button>
              <button
                className={`top-nav-link ${tab === 'restaurants' ? 'active' : ''}`}
                onClick={() => setTab('restaurants')}
              >
                <Compass size={15} /> Kitchens
              </button>
              <button
                className={`top-nav-link ${tab === 'orders' ? 'active' : ''}`}
                onClick={() => setTab('orders')}
              >
                <Package size={15} /> Orders
                {activeOrdersCount > 0 && (
                  <span className="nav-count-dot">{activeOrdersCount}</span>
                )}
              </button>
              <button
                className={`top-nav-link ${tab === 'chat' ? 'active' : ''}`}
                onClick={() => {
                  setAssistantOpen(false)
                  setTab('chat')
                }}
              >
                <Sparkles size={15} /> Genie AI
              </button>
            </nav>

            <div className="topbar-actions">
              <button
                className="cart-trigger-btn"
                onClick={() => setCartDrawerOpen(true)}
                aria-label={`Open cart with ${cart?.item_count ?? 0} items`}
              >
                <ShoppingBag size={15} />
                <span>{cart?.item_count ?? 0}</span>
              </button>

              <button
                className="profile-chip-btn"
                onClick={() => setTab('profile')}
                aria-label="Open profile and preferences"
              >
                <span className="avatar-circle">{initials}</span>
                <span className="profile-chip-label">
                  {profile?.full_name?.split(' ')[0] || 'Profile'}
                </span>
              </button>
            </div>
          </header>

          {/* Module 8 Feature Strip */}
          <div className="subnav-bar" role="navigation" aria-label="Smart food tools">
            <button
              className={`subnav-pill ${tab === 'recommendations' ? 'active' : ''}`}
              onClick={() => setTab('recommendations')}
            >
              <HeartHandshake size={14} /> For You
            </button>
            <button
              className={`subnav-pill ${tab === 'compare' ? 'active' : ''}`}
              onClick={() => setTab('compare')}
            >
              <Scale size={14} /> Compare
            </button>
            <button
              className={`subnav-pill ${tab === 'spending' ? 'active' : ''}`}
              onClick={() => setTab('spending')}
            >
              <BarChart3 size={14} /> Spending Dashboard
            </button>
            <button
              className={`subnav-pill ${tab === 'orders' ? 'active' : ''}`}
              onClick={() => setTab('orders')}
            >
              <Package size={14} /> Track & Reorder
            </button>
            <button
              className={`subnav-pill ${tab === 'profile' ? 'active' : ''}`}
              onClick={() => setTab('profile')}
            >
              <UserIcon size={14} /> Diet & Allergens
            </button>
          </div>

          {/* Main Content Workspace */}
          <main className="main-stage">
            {tab === 'dashboard' && (
              <DashboardPage
                token={token}
                profile={profile}
                activeCity={activeCity}
                restaurants={restaurants}
                loadingRestaurants={loadingRestaurants}
                cart={cart}
                orders={orders}
                onOpenCuisine={(c) => {
                  setSelectedCuisine(c)
                  setSelectedQuery(null)
                  setSelectedRestaurant(null)
                  setTab('restaurants')
                }}
                onOpenRestaurant={(r) => {
                  setSelectedRestaurant(r)
                  setSelectedQuery(null)
                  setTab('restaurants')
                }}
                onSearchSubmit={openSearchFromDashboard}
                onLaunchChatPrompt={(prompt) => {
                  setPendingChatPrompt(prompt)
                  setAssistantOpen(false)
                  setTab('chat')
                }}
                onCartUpdated={setCart}
                onNavigate={(next) => setTab(next)}
                notify={notify}
              />
            )}

            {tab === 'restaurants' && (
              <RestaurantsPage
                token={token}
                defaultCity={activeCity}
                preloadedRestaurants={restaurants}
                initialCuisine={selectedCuisine}
                initialQuery={selectedQuery}
                initialRestaurant={selectedRestaurant}
                onClearInitialSelection={() => {
                  setSelectedCuisine(null)
                  setSelectedQuery(null)
                  setSelectedRestaurant(null)
                }}
                onCartUpdated={setCart}
                notify={notify}
              />
            )}

            <Suspense fallback={<TabFallback />}>
              {tab === 'recommendations' && (
                <RecommendationsPage
                  token={token}
                  city={activeCity}
                  onCartUpdated={setCart}
                  onNavigateRestaurants={() => setTab('restaurants')}
                  notify={notify}
                />
              )}

              {tab === 'compare' && (
                <ComparisonPage
                  token={token}
                  city={activeCity}
                  initialQuery={compareQuery}
                  onConsumeInitialQuery={() => setCompareQuery(null)}
                  onCartUpdated={setCart}
                  notify={notify}
                />
              )}

              {tab === 'spending' && (
                <SpendingDashboardPage
                  token={token}
                  onBrowseRestaurants={() => setTab('restaurants')}
                />
              )}

              {tab === 'orders' && (
                <OrdersPage
                  token={token}
                  orders={orders}
                  loadingOrders={loadingOrders}
                  ordersError={ordersError}
                  cart={cart}
                  restaurants={restaurants}
                  onRefreshOrders={refreshCartAndOrders}
                  onCartUpdated={setCart}
                  onOpenCartDrawer={() => setCartDrawerOpen(true)}
                  onBrowseRestaurants={() => setTab('restaurants')}
                  notify={notify}
                />
              )}

              {tab === 'chat' && (
                <ChatPage
                  token={token}
                  profile={profile}
                  initialPrompt={pendingChatPrompt}
                  onConsumeInitialPrompt={() => setPendingChatPrompt(null)}
                  onSyncCommerceState={refreshCartAndOrders}
                  onCartUpdated={setCart}
                  onViewMenu={handleViewMenuById}
                  onCompare={handleCompareByQuery}
                  notify={notify}
                />
              )}

              {tab === 'profile' && (
                <ProfilePage
                  token={token}
                  user={user}
                  profile={profile}
                  onProfileUpdated={(updated) => {
                    setProfile(updated)
                    if (updated.city) setActiveCity(updated.city)
                  }}
                  onLogout={handleLogout}
                  notify={notify}
                />
              )}
            </Suspense>
          </main>
        </div>

        {/* Right Persistent Cart Panel (Desktop) / Bottom Sheet Drawer (Mobile) */}
        <CartPanel
          token={token}
          cart={cart}
          openMobile={cartDrawerOpen}
          onCloseMobile={() => setCartDrawerOpen(false)}
          onCartChanged={setCart}
          onOrderPlaced={async () => {
            await refreshCartAndOrders()
            setTab('orders')
          }}
          notify={notify}
        />
      </div>

      {/* Floating AI Assistant Drawer */}
      {tab !== 'chat' && (
        <GenieAssistantDrawer
          token={token}
          profile={profile}
          open={assistantOpen}
          onOpenChange={setAssistantOpen}
          onExpandFullChat={() => setTab('chat')}
          onSyncCommerceState={refreshCartAndOrders}
          onCartUpdated={setCart}
          onViewMenu={handleViewMenuById}
          onCompare={handleCompareByQuery}
          notify={notify}
        />
      )}

      {/* Mobile / Tablet Bottom Navigation Bar */}
      <nav className="mobile-bottom-nav" aria-label="Mobile navigation">
        <button
          className={`mobile-nav-btn ${tab === 'dashboard' ? 'active' : ''}`}
          onClick={() => setTab('dashboard')}
        >
          <Home size={19} />
          <span>Home</span>
        </button>
        <button
          className={`mobile-nav-btn ${tab === 'restaurants' ? 'active' : ''}`}
          onClick={() => setTab('restaurants')}
        >
          <Compass size={19} />
          <span>Kitchens</span>
        </button>
        <button
          className={`mobile-nav-btn ${tab === 'chat' ? 'active' : ''}`}
          onClick={() => {
            setAssistantOpen(false)
            setTab('chat')
          }}
        >
          <Sparkles size={19} />
          <span>Genie AI</span>
        </button>
        <button
          className={`mobile-nav-btn ${tab === 'orders' ? 'active' : ''}`}
          onClick={() => setTab('orders')}
        >
          <Package size={19} />
          <span>Orders</span>
        </button>
        <button
          className={`mobile-nav-btn ${tab === 'spending' ? 'active' : ''}`}
          onClick={() => setTab('spending')}
        >
          <BarChart3 size={19} />
          <span>Spending</span>
        </button>
      </nav>

      <ToastHost toasts={toasts} />
    </>
  )
}
