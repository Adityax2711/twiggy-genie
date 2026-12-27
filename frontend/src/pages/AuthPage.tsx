import { useState, type FormEvent } from 'react'
import { AlertTriangle, ShieldCheck, Sparkles, UtensilsCrossed } from 'lucide-react'
import { api } from '../api/client'
import { FoodImage } from '../components/FoodImage'
import type { DietType, User, UserProfile } from '../types/api'
import { CITIES } from '../utils/cuisineVisuals'

interface AuthBootstrap {
  user: User
  profile: UserProfile
  isNewGuest?: boolean
}

interface AuthPageProps {
  onAuthenticated: (token: string, bootstrap?: AuthBootstrap) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

const DIET_OPTIONS: { value: DietType; label: string; hint: string }[] = [
  { value: 'veg', label: 'Veg', hint: 'Vegetarian dishes' },
  { value: 'jain', label: 'Jain', hint: 'No onion, garlic, or root veg' },
  { value: 'eggetarian', label: 'Eggetarian', hint: 'Veg + Egg dishes' },
  { value: 'nonveg', label: 'Non-Veg', hint: 'All dishes allowed' },
]

const ALLERGEN_OPTIONS = ['peanut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish', 'tree_nut']

export function AuthPage({ onAuthenticated, notify }: AuthPageProps) {
  const [mode, setMode] = useState<'profile' | 'login'>('profile')

  // Quick Profile state
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [diet, setDiet] = useState<DietType>('veg')
  const [allergens, setAllergens] = useState<string[]>([])
  const [customAllergy, setCustomAllergy] = useState('')
  const [budgetInput, setBudgetInput] = useState('500')
  const [city, setCity] = useState('Bengaluru')
  const [address, setAddress] = useState('')

  // Login state
  const [loginEmail, setLoginEmail] = useState('')
  const [loginPassword, setLoginPassword] = useState('')

  const [errorBanner, setErrorBanner] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    )
  }

  const handleProfileSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorBanner(null)

    const trimmedName = fullName.trim()
    if (!trimmedName) {
      setErrorBanner('Please enter your full name.')
      return
    }

    const parsedBudget = budgetInput.trim() ? Number(budgetInput.trim()) : 500
    if (Number.isNaN(parsedBudget) || parsedBudget < 50 || parsedBudget > 100000) {
      setErrorBanner('Please enter a valid food budget between ₹50 and ₹1,00,000.')
      return
    }

    const extraAllergens = customAllergy
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean)
    const mergedAllergens = Array.from(new Set([...allergens, ...extraAllergens]))

    setLoading(true)
    try {
      const res = await api.createGuestProfile({
        full_name: trimmedName,
        email: email.trim() || null,
        diet,
        allergens: mergedAllergens,
        default_budget: Math.round(parsedBudget),
        city,
        address: address.trim() || null,
      })
      notify(`Welcome to Twiggy Genie, ${res.profile.full_name || trimmedName}!`)
      onAuthenticated(res.access_token, {
        user: res.user,
        profile: res.profile,
        isNewGuest: true,
      })
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to create your profile.'
      setErrorBanner(msg)
      notify(msg, 'error')
    } finally {
      setLoading(false)
    }
  }

  const handleLoginSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorBanner(null)
    if (!loginEmail.trim() || !loginPassword) {
      setErrorBanner('Please enter your email and password.')
      return
    }
    setLoading(true)
    try {
      const res = await api.login(loginEmail.trim(), loginPassword)
      notify('Welcome back to Twiggy Genie!')
      onAuthenticated(res.access_token)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Invalid email or password.'
      setErrorBanner(msg)
      notify(msg, 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-screen">
      <div className="auth-split">
        {/* Warm Editorial Showcase */}
        <div className="auth-showcase">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <div className="brand-mark">
                <UtensilsCrossed size={21} />
              </div>
              <div>
                <div className="brand-title" style={{ fontSize: '1.25rem' }}>
                  Twiggy Genie
                </div>
                <div className="brand-subtitle">Premium AI Food Ordering</div>
              </div>
            </div>

            <h1 style={{ fontSize: '1.9rem', lineHeight: 1.16 }}>
              Fresh food discovery tailored to your taste, diet & budget.
            </h1>
            <p style={{ color: 'var(--accent-ink)', fontSize: '0.92rem' }}>
              Browse 120 real partner kitchens across 6 Indian cities or chat with Twiggy Genie to
              filter dishes safely and preview server-verified totals before you order.
            </p>
          </div>

          <FoodImage
            src="https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=900&q=80"
            alt="Delicious curated Indian and international meals"
            className="auth-showcase-img"
            loading="eager"
          />

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <span className="pill" style={{ background: 'var(--surface)', color: 'var(--text)' }}>
              <ShieldCheck size={13} color="var(--green)" /> Allergen & Diet Guardrails
            </span>
            <span className="pill" style={{ background: 'var(--surface)', color: 'var(--text)' }}>
              <Sparkles size={13} color="var(--accent-strong)" /> Live MCP AI Assistant
            </span>
          </div>
        </div>

        {/* Auth Form Card */}
        <div className="card auth-card">
          <div className="auth-mode-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'profile'}
              className={`auth-mode-tab ${mode === 'profile' ? 'active' : ''}`}
              onClick={() => {
                setMode('profile')
                setErrorBanner(null)
              }}
            >
              Create Profile
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'login'}
              className={`auth-mode-tab ${mode === 'login' ? 'active' : ''}`}
              onClick={() => {
                setMode('login')
                setErrorBanner(null)
              }}
            >
              Sign In
            </button>
          </div>

          {errorBanner && (
            <div
              role="alert"
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: 8,
                padding: '10px 12px',
                borderRadius: 12,
                background: 'var(--danger-soft)',
                border: '1px solid rgba(217,70,62,0.35)',
                color: 'var(--danger)',
                fontSize: '0.84rem',
                marginBottom: 14,
              }}
            >
              <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <span>{errorBanner}</span>
            </div>
          )}

          {mode === 'profile' ? (
            <form onSubmit={handleProfileSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
              <div>
                <h2 style={{ fontSize: '1.25rem' }}>Personalize your dining profile</h2>
                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 3 }}>
                  Quick setup — no password required.
                </p>
              </div>

              <div className="form-row-2">
                <div>
                  <label className="field-label" htmlFor="onboarding-name">
                    Full Name <span style={{ color: 'var(--danger)' }}>*</span>
                  </label>
                  <input
                    id="onboarding-name"
                    className="input"
                    type="text"
                    required
                    placeholder="e.g., Aditya Raj"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="onboarding-email">
                    Email <span style={{ fontWeight: 400 }}>(optional)</span>
                  </label>
                  <input
                    id="onboarding-email"
                    className="input"
                    type="email"
                    placeholder="you@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
              </div>

              <div>
                <label className="field-label">
                  Dietary Preference <span style={{ color: 'var(--danger)' }}>*</span>
                </label>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                  {DIET_OPTIONS.map((opt) => {
                    const selected = diet === opt.value
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setDiet(opt.value)}
                        style={{
                          textAlign: 'left',
                          padding: '9px 11px',
                          borderRadius: 12,
                          border: selected
                            ? '2px solid var(--green)'
                            : '1px solid var(--border-strong)',
                          background: selected ? 'var(--green-soft)' : 'var(--bg)',
                          color: 'var(--text)',
                          transition: 'all 0.16s ease',
                        }}
                      >
                        <div style={{ fontWeight: 700, fontSize: '0.86rem' }}>{opt.label}</div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', marginTop: 1 }}>
                          {opt.hint}
                        </div>
                      </button>
                    )
                  })}
                </div>
              </div>

              <div>
                <label className="field-label">
                  Food Allergies <span style={{ fontWeight: 400 }}>(optional)</span>
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
                  {ALLERGEN_OPTIONS.map((item) => {
                    const active = allergens.includes(item)
                    return (
                      <button
                        key={item}
                        type="button"
                        className="pill"
                        style={{
                          padding: '5px 10px',
                          border: active
                            ? '1px solid var(--accent-strong)'
                            : '1px solid var(--border-strong)',
                          background: active ? 'var(--accent-soft)' : 'var(--bg)',
                          color: active ? 'var(--accent-ink)' : 'var(--text-secondary)',
                        }}
                        onClick={() => toggleAllergen(item)}
                      >
                        {item.replace('_', ' ')}
                      </button>
                    )
                  })}
                </div>
                <input
                  className="input"
                  type="text"
                  placeholder="Other allergies (comma-separated, e.g., sesame)"
                  value={customAllergy}
                  onChange={(e) => setCustomAllergy(e.target.value)}
                />
              </div>

              <div className="form-row-2">
                <div>
                  <label className="field-label" htmlFor="onboarding-budget">
                    Meal Budget (₹)
                  </label>
                  <input
                    id="onboarding-budget"
                    className="input"
                    type="number"
                    min={50}
                    max={100000}
                    value={budgetInput}
                    onChange={(e) => setBudgetInput(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="onboarding-city">
                    City
                  </label>
                  <select
                    id="onboarding-city"
                    className="select"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="field-label" htmlFor="onboarding-address">
                  Delivery Address <span style={{ fontWeight: 400 }}>(optional)</span>
                </label>
                <input
                  id="onboarding-address"
                  className="input"
                  type="text"
                  placeholder="House/Flat no., street, landmark"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                />
              </div>

              <button
                className="btn btn-primary btn-pill"
                type="submit"
                disabled={loading}
                style={{ marginTop: 6, padding: '12px 18px', fontSize: '0.94rem' }}
              >
                {loading ? 'Creating your profile...' : 'Start Ordering'}
              </button>
            </form>
          ) : (
            <form onSubmit={handleLoginSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div>
                <h2 style={{ fontSize: '1.25rem' }}>Welcome back</h2>
                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 3 }}>
                  Sign in with your registered email and password.
                </p>
              </div>
              <div>
                <label className="field-label" htmlFor="login-email">
                  Email Address
                </label>
                <input
                  id="login-email"
                  className="input"
                  type="email"
                  required
                  placeholder="you@example.com"
                  value={loginEmail}
                  onChange={(e) => setLoginEmail(e.target.value)}
                />
              </div>
              <div>
                <label className="field-label" htmlFor="login-password">
                  Password
                </label>
                <input
                  id="login-password"
                  className="input"
                  type="password"
                  required
                  placeholder="Enter your password"
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                />
              </div>
              <button
                className="btn btn-primary btn-pill"
                type="submit"
                disabled={loading}
                style={{ marginTop: 6, padding: '12px 18px', fontSize: '0.94rem' }}
              >
                {loading ? 'Signing in...' : 'Sign In'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
