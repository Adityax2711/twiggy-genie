import { useState, type FormEvent } from 'react'
import { CheckCircle2, Sparkles } from 'lucide-react'
import { api } from '../api/client'
import type { DietType, UserProfile } from '../types/api'
import { CITIES } from '../utils/cuisineVisuals'

interface OnboardingPageProps {
  token: string
  phoneNumber?: string | null
  onCompleted: (profile: UserProfile) => void
  onLogout: () => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

const ALLERGENS = ['peanut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish', 'tree_nut']

export function OnboardingPage({
  token,
  phoneNumber,
  onCompleted,
  onLogout,
  notify,
}: OnboardingPageProps) {
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState<DietType>('veg')
  const [allergens, setAllergens] = useState<string[]>([])
  const [budget, setBudget] = useState(500)
  const [address, setAddress] = useState('')
  const [saving, setSaving] = useState(false)

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const profile = await api.completeProfile(token, {
        full_name: fullName.trim() || null,
        email: email.trim() || null,
        city,
        address: address.trim() || null,
        diet,
        allergens,
        default_budget: budget,
      })
      notify('Profile saved! Welcome to Twiggy Genie.')
      onCompleted(profile)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to save profile', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="auth-screen">
      <div className="card auth-card" style={{ maxWidth: 540 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 40,
                height: 40,
                borderRadius: 12,
                background: 'var(--lavender-soft)',
                color: 'var(--lavender-deep)',
                display: 'grid',
                placeItems: 'center',
                border: '1px solid var(--lavender)',
              }}
            >
              <Sparkles size={19} />
            </div>
            <div>
              <h1 style={{ fontSize: '1.28rem' }}>Complete Your Taste Profile</h1>
              <p style={{ fontSize: '0.8rem', color: 'var(--olive-muted)' }}>
                Verified {phoneNumber || 'mobile number'} · Used by Genie AI for safe ordering
              </p>
            </div>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onLogout} type="button">
            Sign Out
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div>
              <label className="field-label">Full Name</label>
              <input
                className="input"
                required
                placeholder="Aditya Raj"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label">Email (optional)</label>
              <input
                className="input"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div>
              <label className="field-label">City</label>
              <select className="select" value={city} onChange={(e) => setCity(e.target.value)}>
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

          <div style={{ display: 'grid', gridTemplateColumns: '140px 1fr', gap: 10 }}>
            <div>
              <label className="field-label">Budget (INR)</label>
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
              <label className="field-label">Delivery Address</label>
              <input
                className="input"
                placeholder="100 Feet Road, Indiranagar"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
              />
            </div>
          </div>

          <div>
            <label className="field-label">Food Allergies to Avoid</label>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>
              {ALLERGENS.map((a) => {
                const active = allergens.includes(a)
                return (
                  <button
                    key={a}
                    type="button"
                    className="pill"
                    style={{
                      padding: '6px 12px',
                      border: active
                        ? '1px solid var(--coral)'
                        : '1px solid var(--border-strong)',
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

          <button className="btn btn-primary" type="submit" disabled={saving} style={{ marginTop: 4 }}>
            <CheckCircle2 size={16} /> {saving ? 'Saving Profile...' : 'Continue to Dashboard'}
          </button>
        </form>
      </div>
    </div>
  )
}
