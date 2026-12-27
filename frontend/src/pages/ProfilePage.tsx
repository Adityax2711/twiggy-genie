import { useEffect, useState, type FormEvent } from 'react'
import { LogOut, Save, ShieldCheck } from 'lucide-react'
import { api } from '../api/client'
import type { DietType, User, UserProfile } from '../types/api'
import { CITIES, formatINR, getDietLabel } from '../utils/cuisineVisuals'

interface ProfilePageProps {
  token: string
  user: User | null
  profile: UserProfile | null
  onProfileUpdated: (profile: UserProfile) => void
  onLogout: () => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

const ALLERGENS = ['peanut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish', 'tree_nut']

export function ProfilePage({
  token,
  user,
  profile,
  onProfileUpdated,
  onLogout,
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
      notify('Preferences saved! Genie AI will use these immediately.')
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update profile', 'error')
    } finally {
      setSaving(false)
    }
  }

  const initials = (profile?.full_name || user?.email || 'TG').slice(0, 2).toUpperCase()

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18, maxWidth: 680 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h1 style={{ fontSize: '1.5rem' }}>Profile & Dietary Preferences</h1>
          <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', marginTop: 4 }}>
            Your verified preferences power dish filters and Twiggy Genie safety guardrails.
          </p>
        </div>
        <button className="btn btn-danger-soft btn-sm btn-pill" onClick={onLogout}>
          <LogOut size={14} /> Sign Out
        </button>
      </div>

      {/* Summary Banner */}
      <div
        className="card"
        style={{
          padding: '16px 20px',
          display: 'flex',
          alignItems: 'center',
          gap: 14,
          flexWrap: 'wrap',
          background: 'var(--accent-soft)',
          borderColor: 'rgba(242, 169, 0, 0.35)',
        }}
      >
        <div className="avatar-circle" style={{ width: 46, height: 46, fontSize: '1rem' }}>
          {initials}
        </div>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: '1.05rem' }}>
            {profile?.full_name || 'Twiggy Diner'}
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--accent-ink)' }}>
            {user?.email || 'Guest profile'} · {profile?.city || city} · Budget{' '}
            {formatINR(profile?.default_budget ?? budget)}
          </div>
        </div>
        <span className="pill pill-green">
          <ShieldCheck size={13} /> {getDietLabel(profile?.diet)}
        </span>
      </div>

      <form
        className="card"
        style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 15 }}
        onSubmit={handleSave}
      >
        <div>
          <label className="field-label">Full Name</label>
          <input
            className="input"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Your name"
          />
        </div>

        <div className="form-row-2">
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
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-Vegetarian</option>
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
          <label className="field-label">Default Meal Budget (INR)</label>
          <input
            className="input"
            type="number"
            min={50}
            max={100000}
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
                    border: active
                      ? '1.5px solid var(--accent-strong)'
                      : '1px solid var(--border-strong)',
                    background: active ? 'var(--accent-soft)' : 'var(--bg)',
                    color: active ? 'var(--accent-ink)' : 'var(--text-secondary)',
                  }}
                  onClick={() => toggleAllergen(a)}
                >
                  {a.replace('_', ' ')}
                </button>
              )
            })}
          </div>
        </div>

        <button
          className="btn btn-primary btn-pill"
          type="submit"
          disabled={saving}
          style={{ alignSelf: 'flex-start', padding: '11px 20px' }}
        >
          <Save size={15} /> {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </form>
    </div>
  )
}
