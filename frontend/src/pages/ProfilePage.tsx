import { useEffect, useState, type FormEvent } from 'react'
import { Save } from 'lucide-react'
import { api } from '../api/client'
import type { DietType, UserProfile } from '../types/api'
import { CITIES } from '../utils/cuisineVisuals'

interface ProfilePageProps {
  token: string
  profile: UserProfile | null
  onProfileUpdated: (profile: UserProfile) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

const ALLERGENS = ['peanut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish', 'tree_nut']

export function ProfilePage({
  token,
  profile,
  onProfileUpdated,
  notify,
}: ProfilePageProps) {
  const [fullName, setFullName] = useState(profile?.full_name || '')
  const [city, setCity] = useState(profile?.city || 'Bengaluru')
  const [address, setAddress] = useState(profile?.address || '')
  const [diet, setDiet] = useState<DietType>(profile?.diet || 'veg')
  const [budget, setBudget] = useState(profile?.default_budget || 500)
  const [allergens, setAllergens] = useState<string[]>(profile?.allergens || [])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!profile) return
    setFullName(profile.full_name || '')
    setCity(profile.city)
    setAddress(profile.address || '')
    setDiet(profile.diet)
    setBudget(profile.default_budget)
    setAllergens(profile.allergens)
  }, [profile])

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updated = await api.updateProfile(token, {
        full_name: fullName || null,
        city,
        address: address || null,
        diet,
        allergens,
        default_budget: budget,
      })
      onProfileUpdated(updated)
      notify('Profile preferences saved! Genie AI will use these immediately.')
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update profile', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18, maxWidth: 640 }}>
      <div>
        <h1 style={{ fontSize: '1.45rem' }}>Dietary & Delivery Profile</h1>
        <p style={{ fontSize: '0.88rem', color: 'var(--olive-muted)', marginTop: 4 }}>
          Twiggy Genie uses these verified preferences to filter safe dishes and budget options.
        </p>
      </div>

      <form className="card" style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 14 }} onSubmit={handleSave}>
        <div>
          <label className="field-label">Full Name</label>
          <input
            className="input"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Your name"
          />
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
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
            <label className="field-label">Diet Preference</label>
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
          <label className="field-label">Delivery Address</label>
          <input
            className="input"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="100 Feet Road, Indiranagar"
          />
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
          <label className="field-label">Allergens to Exclude</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {ALLERGENS.map((a) => {
              const active = allergens.includes(a)
              return (
                <button
                  key={a}
                  type="button"
                  className="pill"
                  style={{
                    padding: '6px 12px',
                    border: active ? '1px solid var(--coral)' : '1px solid var(--border-strong)',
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

        <button className="btn btn-primary" type="submit" disabled={saving} style={{ alignSelf: 'flex-start' }}>
          <Save size={15} /> {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </form>
    </div>
  )
}
