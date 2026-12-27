import { useState, type FormEvent } from 'react'
import { Sparkles, UtensilsCrossed } from 'lucide-react'
import { api } from '../api/client'
import type { DietType } from '../types/api'
import { CITIES } from '../utils/cuisineVisuals'

interface AuthPageProps {
  onAuthenticated: (token: string) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

const ALLERGEN_OPTIONS = ['peanut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish', 'tree_nut']

export function AuthPage({ onAuthenticated, notify }: AuthPageProps) {
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState<DietType>('veg')
  const [budget, setBudget] = useState(500)
  const [allergens, setAllergens] = useState<string[]>([])
  const [loading, setLoading] = useState(false)

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    )
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setLoading(true)
    try {
      if (mode === 'login') {
        const res = await api.login(email, password)
        notify('Welcome back to Twiggy Genie!')
        onAuthenticated(res.access_token)
      } else {
        const res = await api.signup({
          email,
          password,
          full_name: fullName || null,
          city,
          diet,
          allergens,
          default_budget: budget,
        })
        notify('Account created! Welcome to Twiggy Genie.')
        onAuthenticated(res.access_token)
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Authentication failed', 'error')
    } finally {
      setLoading(false)
    }
  }

  const handleQuickDemo = async () => {
    setLoading(true)
    try {
      const res = await api.quickDemoToken({
        diet,
        allergens,
        city,
        budget,
      })
      notify(`Started fresh ${diet.toUpperCase()} demo session in ${city}!`)
      onAuthenticated(res.token)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Demo login failed', 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-screen">
      <div className="card auth-card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18 }}>
          <div className="brand-mark">
            <UtensilsCrossed size={21} />
          </div>
          <div>
            <h1 style={{ fontSize: '1.35rem' }}>Twiggy Genie</h1>
            <p style={{ fontSize: '0.84rem', color: 'var(--olive-muted)' }}>
              Fresh food discovery with your personal AI ordering assistant
            </p>
          </div>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 1fr',
            gap: 8,
            padding: 4,
            background: 'var(--ivory)',
            borderRadius: 12,
            border: '1px solid var(--border)',
            marginBottom: 18,
          }}
        >
          <button
            type="button"
            className={`btn btn-sm ${mode === 'login' ? 'btn-primary' : 'btn-ghost'}`}
            style={{ border: 'none' }}
            onClick={() => setMode('login')}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === 'signup' ? 'btn-primary' : 'btn-ghost'}`}
            style={{ border: 'none' }}
            onClick={() => setMode('signup')}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div>
            <label className="field-label">Email</label>
            <input
              className="input"
              type="email"
              required
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div>
            <label className="field-label">Password</label>
            <input
              className="input"
              type="password"
              required
              minLength={mode === 'signup' ? 8 : 1}
              placeholder={mode === 'signup' ? 'At least 8 characters' : 'Your password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {mode === 'signup' && (
            <>
              <div>
                <label className="field-label">Full Name</label>
                <input
                  className="input"
                  placeholder="Aarav Sharma"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className="field-label">City</label>
                  <select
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
                <div>
                  <label className="field-label">Dietary Preference</label>
                  <select
                    className="select"
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as DietType)}
                  >
                    <option value="veg">Veg</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-Veg</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="field-label">Default Budget (INR)</label>
                <input
                  className="input"
                  type="number"
                  min={100}
                  max={10000}
                  value={budget}
                  onChange={(e) => setBudget(Number(e.target.value) || 500)}
                />
              </div>

              <div>
                <label className="field-label">Allergens to Avoid</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {ALLERGEN_OPTIONS.map((a) => {
                    const active = allergens.includes(a)
                    return (
                      <button
                        key={a}
                        type="button"
                        className={`pill ${active ? 'pill-coral' : 'pill-sage'}`}
                        style={{
                          border: active
                            ? '1px solid var(--coral)'
                            : '1px solid var(--border)',
                          background: active ? 'var(--coral-soft)' : 'var(--ivory)',
                          color: active ? '#C2573E' : 'var(--olive-muted)',
                        }}
                        onClick={() => toggleAllergen(a)}
                      >
                        {a}
                      </button>
                    )
                  })}
                </div>
              </div>
            </>
          )}

          <button className="btn btn-primary" type="submit" disabled={loading}>
            {loading ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        <div
          style={{
            marginTop: 18,
            paddingTop: 16,
            borderTop: '1px dashed var(--border-strong)',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
          }}
        >
          <p style={{ fontSize: '0.78rem', color: 'var(--olive-muted)', textAlign: 'center' }}>
            Want to explore immediately with an isolated session?
          </p>
          <button
            type="button"
            className="btn btn-lavender"
            onClick={handleQuickDemo}
            disabled={loading}
          >
            <Sparkles size={16} /> Launch Instant Demo Session ({city}, {diet})
          </button>
        </div>
      </div>
    </div>
  )
}
