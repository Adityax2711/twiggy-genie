import { useState, type FormEvent } from 'react'
import { AlertTriangle, Sparkles, UtensilsCrossed } from 'lucide-react'
import { api } from '../api/client'
import type { DietType } from '../types/api'
import { CITIES } from '../utils/cuisineVisuals'

interface AuthPageProps {
  onAuthenticated: (token: string) => void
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
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [diet, setDiet] = useState<DietType>('veg')
  const [allergens, setAllergens] = useState<string[]>([])
  const [customAllergy, setCustomAllergy] = useState('')
  const [budgetInput, setBudgetInput] = useState('500')
  const [city, setCity] = useState('Bengaluru')
  const [address, setAddress] = useState('')
  const [errorBanner, setErrorBanner] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    )
  }

  const handleSubmit = async (e: FormEvent) => {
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
      onAuthenticated(res.access_token)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to create your profile.'
      setErrorBanner(msg)
      notify(msg, 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-screen">
      <div className="card auth-card" style={{ maxWidth: 500, width: '100%' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 20 }}>
          <div className="brand-mark">
            <UtensilsCrossed size={22} />
          </div>
          <div>
            <h1 style={{ fontSize: '1.4rem', lineHeight: 1.2 }}>Welcome to Twiggy Genie</h1>
            <p style={{ fontSize: '0.86rem', color: 'var(--olive-muted)', marginTop: 3 }}>
              Fresh food discovery with your personal AI ordering assistant.
            </p>
          </div>
        </div>

        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            padding: '6px 12px',
            borderRadius: 999,
            background: 'var(--lavender-soft)',
            color: 'var(--olive)',
            fontSize: '0.78rem',
            fontWeight: 600,
            marginBottom: 16,
          }}
        >
          <Sparkles size={14} /> Personalize your AI diet, allergy & budget guardrails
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
              background: '#FEECE8',
              border: '1px solid var(--coral)',
              color: '#9C3B24',
              fontSize: '0.84rem',
              marginBottom: 14,
            }}
          >
            <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{errorBanner}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div>
            <label className="field-label" htmlFor="onboarding-name">
              Full Name <span style={{ color: 'var(--coral)' }}>*</span>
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
              Email <span style={{ color: 'var(--olive-muted)', fontWeight: 400 }}>(optional)</span>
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

          <div>
            <label className="field-label">
              Dietary Preference <span style={{ color: 'var(--coral)' }}>*</span>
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
                      padding: '10px 12px',
                      borderRadius: 12,
                      border: selected
                        ? '2px solid var(--sage-dark)'
                        : '1px solid var(--border)',
                      background: selected ? 'var(--sage-soft)' : 'var(--ivory)',
                      color: 'var(--olive)',
                      cursor: 'pointer',
                      transition: 'all 0.16s ease',
                    }}
                  >
                    <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>{opt.label}</div>
                    <div style={{ fontSize: '0.74rem', color: 'var(--olive-muted)', marginTop: 2 }}>
                      {opt.hint}
                    </div>
                  </button>
                )
              })}
            </div>
          </div>

          <div>
            <label className="field-label">
              Food Allergies{' '}
              <span style={{ color: 'var(--olive-muted)', fontWeight: 400 }}>(optional)</span>
            </label>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
              {ALLERGEN_OPTIONS.map((item) => {
                const active = allergens.includes(item)
                return (
                  <button
                    key={item}
                    type="button"
                    className={`pill ${active ? 'pill-coral' : 'pill-sage'}`}
                    style={{
                      border: active ? '1px solid var(--coral)' : '1px solid var(--border)',
                      background: active ? 'var(--coral-soft)' : 'var(--ivory)',
                      color: active ? '#C2573E' : 'var(--olive-muted)',
                      cursor: 'pointer',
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
              placeholder="Other allergies (comma-separated, e.g., sesame, mustard)"
              value={customAllergy}
              onChange={(e) => setCustomAllergy(e.target.value)}
            />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div>
              <label className="field-label" htmlFor="onboarding-budget">
                Food Budget (₹){' '}
                <span style={{ color: 'var(--olive-muted)', fontWeight: 400 }}>(optional)</span>
              </label>
              <input
                id="onboarding-budget"
                className="input"
                type="number"
                min={50}
                max={100000}
                placeholder="500"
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
              Delivery Address{' '}
              <span style={{ color: 'var(--olive-muted)', fontWeight: 400 }}>(optional)</span>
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
            className="btn btn-primary"
            type="submit"
            disabled={loading}
            style={{ marginTop: 4, padding: '12px 18px', fontSize: '0.96rem' }}
          >
            {loading ? 'Creating your profile...' : 'Create My Profile'}
          </button>
        </form>
      </div>
    </div>
  )
}
