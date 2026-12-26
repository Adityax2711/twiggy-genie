import { useCallback, useEffect, useState } from 'react'
import {
  Compass,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  ShoppingBag,
  Sparkles,
  User as UserIcon,
  UtensilsCrossed,
} from 'lucide-react'
import { SpeedInsights } from '@vercel/speed-insights/react'
import { api, ApiError } from './api/client'
import { CartPanel } from './components/CartPanel'
import { ToastHost, type ToastItem } from './components/ToastHost'
import { AuthPage } from './pages/AuthPage'
import { ChatPage } from './pages/ChatPage'
import { DashboardPage } from './pages/DashboardPage'
import { OnboardingPage } from './pages/OnboardingPage'
import { OrdersPage } from './pages/OrdersPage'
import { ProfilePage } from './pages/ProfilePage'
import { RestaurantsPage } from './pages/RestaurantsPage'
import type { Cart, Order, Restaurant, User, UserProfile } from './types/api'

type TabKey = 'dashboard' | 'chat' | 'restaurants' | 'orders' | 'profile'

const TOKEN_STORAGE_KEY = 'twiggy_genie_token'

export function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY),
  )
  const [tab, setTab] = useState<TabKey>('dashboard')
  const [user, setUser] = useState<User | null>(null)
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [needsOnboarding, setNeedsOnboarding] = useState(false)
  const [cart, setCart] = useState<Cart | null>(null)
  const [orders, setOrders] = useState<Order[]>([])
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [loadingRestaurants, setLoadingRestaurants] = useState(false)

  const [selectedCuisine, setSelectedCuisine] = useState<string | null>(null)
  const [selectedRestaurant, setSelectedRestaurant] = useState<Restaurant | null>(null)
  const [pendingChatPrompt, setPendingChatPrompt] = useState<string | null>(null)

  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false)
  const [toasts, setToasts] = useState<ToastItem[]>([])

  const notify = useCallback((message: string, type: 'success' | 'error' = 'success') => {
    const id = Date.now() + Math.random()
    setToasts((prev) => [...prev, { id, message, type }])
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, 3400)
  }, [])

  const handleLogout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    setToken(null)
    setUser(null)
    setProfile(null)
    setCart(null)
    setOrders([])
  }, [])

  const refreshCartAndOrders = useCallback(async () => {
    if (!token) return
    try {
      const [c, o] = await Promise.all([api.getCart(token), api.listOrders(token)])
      setCart(c)
      setOrders(o.items)
    } catch {
      // ignore transient sync error
    }
  }, [token])

  useEffect(() => {
    if (!token) return
    let cancelled = false
    setLoadingRestaurants(true)
    Promise.all([
      api.me(token),
      api.getProfile(token).catch((err) => {
        if (err instanceof ApiError && err.status === 404) return null
        throw err
      }),
      api.getCart(token),
      api.listOrders(token),
      api.listRestaurants({ limit: 120 }),
    ])
      .then(([u, p, c, o, r]) => {
        if (cancelled) return
        setUser(u)
        setProfile(p)
        setNeedsOnboarding(p === null)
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
        if (!cancelled) setLoadingRestaurants(false)
      })
    return () => {
      cancelled = true
    }
  }, [token, handleLogout, notify])

  const handleAuthenticated = (newToken: string, profileCompleted: boolean) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken)
    setNeedsOnboarding(!profileCompleted)
    setToken(newToken)
    setTab('dashboard')
  }

  if (!token) {
    return (
      <>
        <AuthPage onAuthenticated={handleAuthenticated} notify={notify} />
        <ToastHost toasts={toasts} />
        <SpeedInsights />
      </>
    )
  }

  if (needsOnboarding) {
    return (
      <>
        <OnboardingPage
          token={token}
          phoneNumber={user?.phone_number}
          onCompleted={(completedProfile) => {
            setProfile(completedProfile)
            setNeedsOnboarding(false)
            setTab('dashboard')
          }}
          onLogout={handleLogout}
          notify={notify}
        />
        <ToastHost toasts={toasts} />
        <SpeedInsights />
      </>
    )
  }

  const navItems: { key: TabKey; label: string; icon: typeof LayoutDashboard; badge?: number; ai?: boolean }[] = [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { key: 'chat', label: 'Genie AI Chat', icon: Sparkles, ai: true },
    { key: 'restaurants', label: 'Restaurants', icon: Compass },
    { key: 'orders', label: 'Order Tracking', icon: Package, badge: orders.length || undefined },
    { key: 'profile', label: 'Profile & Diet', icon: UserIcon },
  ]

  const initials = (profile?.full_name || user?.email || 'TG').slice(0, 2).toUpperCase()

  return (
    <>
      <div className="mobile-topbar">
        <button className="btn btn-ghost btn-sm" onClick={() => setSidebarOpen(true)} aria-label="Open menu">
          <Menu size={18} />
        </button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <UtensilsCrossed size={18} color="var(--sage-dark)" />
          <strong style={{ fontFamily: 'var(--font-display)' }}>Twiggy Genie</strong>
        </div>
        <button
          className="btn btn-primary btn-sm"
          onClick={() => setCartDrawerOpen(true)}
          aria-label="Open cart"
        >
          <ShoppingBag size={15} /> {cart?.item_count ?? 0}
        </button>
      </div>

      <div
        className={`drawer-backdrop ${sidebarOpen || cartDrawerOpen ? 'open' : ''}`}
        onClick={() => {
          setSidebarOpen(false)
          setCartDrawerOpen(false)
        }}
      />

      <div className="app-shell">
        {/* Left Sidebar */}
        <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
          <div className="brand-lockup">
            <div className="brand-mark">
              <UtensilsCrossed size={20} />
            </div>
            <div>
              <div className="brand-title">Twiggy Genie</div>
              <div className="brand-subtitle">Smart Food Dashboard</div>
            </div>
          </div>

          <nav className="nav-list">
            {navItems.map((item) => {
              const Icon = item.icon
              const isActive = tab === item.key
              const activeClass = isActive ? (item.ai ? 'active-ai' : 'active') : ''
              return (
                <button
                  key={item.key}
                  className={`nav-item ${activeClass}`}
                  onClick={() => {
                    setTab(item.key)
                    setSidebarOpen(false)
                  }}
                >
                  <Icon size={18} />
                  <span>{item.label}</span>
                  {item.badge ? <span className="nav-badge">{item.badge}</span> : null}
                </button>
              )
            })}
          </nav>

          <div className="sidebar-profile-card">
            <div className="sidebar-profile-row">
              <div className="avatar-circle">{initials}</div>
              <div style={{ minWidth: 0 }}>
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: '0.86rem',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {profile?.full_name || 'Twiggy Diner'}
                </div>
                <div style={{ fontSize: '0.74rem', color: 'var(--olive-muted)' }}>
                  {profile?.city || 'Bengaluru'} · {profile?.diet?.toUpperCase() || 'VEG'}
                </div>
              </div>
            </div>
            <button
              className="btn btn-ghost btn-sm"
              style={{ width: '100%' }}
              onClick={handleLogout}
            >
              <LogOut size={14} /> Sign Out
            </button>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="main-stage">
          {tab === 'dashboard' && (
            <DashboardPage
              profile={profile}
              restaurants={restaurants}
              loadingRestaurants={loadingRestaurants}
              cart={cart}
              orders={orders}
              onOpenCuisine={(c) => {
                setSelectedCuisine(c)
                setSelectedRestaurant(null)
                setTab('restaurants')
              }}
              onOpenRestaurant={(r) => {
                setSelectedRestaurant(r)
                setTab('restaurants')
              }}
              onLaunchChatPrompt={(prompt) => {
                setPendingChatPrompt(prompt)
                setTab('chat')
              }}
              onNavigate={(next) => setTab(next)}
            />
          )}

          {tab === 'chat' && (
            <ChatPage
              token={token}
              profile={profile}
              initialPrompt={pendingChatPrompt}
              onConsumeInitialPrompt={() => setPendingChatPrompt(null)}
              onSyncCommerceState={refreshCartAndOrders}
              notify={notify}
            />
          )}

          {tab === 'restaurants' && (
            <RestaurantsPage
              token={token}
              defaultCity={profile?.city || ''}
              initialCuisine={selectedCuisine}
              initialRestaurant={selectedRestaurant}
              onClearInitialSelection={() => {
                setSelectedCuisine(null)
                setSelectedRestaurant(null)
              }}
              onCartUpdated={setCart}
              notify={notify}
            />
          )}

          {tab === 'orders' && (
            <OrdersPage
              token={token}
              orders={orders}
              onRefreshOrders={refreshCartAndOrders}
              notify={notify}
            />
          )}

          {tab === 'profile' && (
            <ProfilePage
              token={token}
              profile={profile}
              onProfileUpdated={setProfile}
              notify={notify}
            />
          )}
        </main>

        {/* Right Live Cart Panel / Drawer */}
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

      <ToastHost toasts={toasts} />
      <SpeedInsights />
    </>
  )
}
