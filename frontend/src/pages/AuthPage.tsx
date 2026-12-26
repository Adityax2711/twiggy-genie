import { useEffect, useState, type FormEvent } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Phone,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react'
import { api } from '../api/client'
import {
  ensureMsg91WidgetReady,
  getMsg91WidgetConfig,
  loadMsg91WidgetConfig,
  retryMsg91Otp,
  sendMsg91Otp,
  verifyMsg91Otp,
} from '../utils/msg91Widget'

interface AuthPageProps {
  onAuthenticated: (token: string, profileCompleted: boolean) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function AuthPage({ onAuthenticated, notify }: AuthPageProps) {
  const [widgetConfig, setWidgetConfig] = useState(() => getMsg91WidgetConfig())
  const [step, setStep] = useState<'phone' | 'otp'>('phone')

  useEffect(() => {
    let active = true
    void (async () => {
      const cfg = widgetConfig.configured
        ? widgetConfig
        : await loadMsg91WidgetConfig()
      if (!active) return
      if (cfg.configured && !widgetConfig.configured) {
        setWidgetConfig(cfg)
      }
      if (cfg.configured) {
        // Pre-initialize the official MSG91 Web SDK on page load so it is ready
        // before the user clicks Send OTP (prevents first-click init race).
        try {
          await ensureMsg91WidgetReady()
        } catch {
          // If preload fails (e.g. transient network), Send OTP will retry and show the error.
        }
      }
    })()
    return () => {
      active = false
    }
  }, [widgetConfig.configured])
  const [phoneDigits, setPhoneDigits] = useState('')
  const [normalizedPhone, setNormalizedPhone] = useState('')
  const [otp, setOtp] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [errorBanner, setErrorBanner] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [cooldown])

  const handleSendOtp = async (e: FormEvent) => {
    e.preventDefault()
    setErrorBanner(null)
    const cleanDigits = phoneDigits.replace(/\D/g, '')
    if (cleanDigits.length !== 10 || !/^[6-9]/.test(cleanDigits)) {
      setErrorBanner('Enter a valid 10-digit Indian mobile number starting with 6–9.')
      return
    }

    setLoading(true)
    try {
      await sendMsg91Otp(cleanDigits)
      setNormalizedPhone(`+91${cleanDigits}`)
      setCooldown(30)
      setOtp('')
      setStep('otp')
      notify('OTP sent via SMS to your mobile number!')
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to send OTP via MSG91'
      setErrorBanner(msg)
      notify(msg, 'error')
    } finally {
      setLoading(false)
    }
  }

  const handleResendOtp = async () => {
    if (cooldown > 0 || loading) return
    setErrorBanner(null)
    setLoading(true)
    try {
      await retryMsg91Otp()
      setCooldown(30)
      notify('OTP resent via SMS!')
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to resend OTP'
      setErrorBanner(msg)
      notify(msg, 'error')
    } finally {
      setLoading(false)
    }
  }

  const handleVerifyOtp = async (e: FormEvent) => {
    e.preventDefault()
    setErrorBanner(null)
    const cleanOtp = otp.replace(/\D/g, '')
    if (cleanOtp.length < 4 || cleanOtp.length > 6) {
      setErrorBanner('Please enter the OTP code received via SMS.')
      return
    }

    setLoading(true)
    try {
      // 1. Verify OTP with MSG91 Web SDK -> receive signed MSG91 access token
      const msg91AccessToken = await verifyMsg91Otp(cleanOtp)
      // 2. Verify MSG91 access token server-side & exchange for Twiggy JWT
      const res = await api.verifyMsg91Widget(normalizedPhone, msg91AccessToken)
      notify(
        res.profile_completed
          ? 'Welcome back to Twiggy Genie!'
          : 'Phone verified! Complete your dietary profile to continue.',
      )
      onAuthenticated(res.access_token, res.profile_completed)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'OTP verification failed'
      setErrorBanner(msg)
      notify(msg, 'error')
    } finally {
      setLoading(false)
    }
  }

  const handleQuickDemo = async () => {
    setLoading(true)
    setErrorBanner(null)
    try {
      const res = await api.quickDemoToken({
        diet: 'veg',
        allergens: ['peanut'],
        city: 'Bengaluru',
        budget: 500,
      })
      notify('Started fresh demo session in Bengaluru!')
      onAuthenticated(res.token, true)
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
            <h1 style={{ fontSize: '1.38rem' }}>Twiggy Genie</h1>
            <p style={{ fontSize: '0.84rem', color: 'var(--olive-muted)' }}>
              {step === 'phone'
                ? 'Sign in or register with your mobile number via MSG91 SMS'
                : `Enter the OTP sent via SMS to ${normalizedPhone}`}
            </p>
          </div>
        </div>

        {!widgetConfig.configured && (
          <div
            style={{
              padding: '10px 13px',
              borderRadius: 10,
              background: 'var(--butter-soft)',
              border: '1px solid var(--butter)',
              color: '#7A5B0B',
              fontSize: '0.8rem',
              fontWeight: 600,
              marginBottom: 14,
              display: 'flex',
              gap: 8,
              alignItems: 'flex-start',
            }}
          >
            <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>
              MSG91 Widget not configured yet. Add <code>VITE_MSG91_WIDGET_ID</code> and{' '}
              <code>VITE_MSG91_TOKEN_AUTH</code> to <code>frontend/.env</code> and restart Vite.
            </span>
          </div>
        )}

        {errorBanner && (
          <div
            role="alert"
            style={{
              padding: '10px 13px',
              borderRadius: 10,
              background: 'var(--danger-soft)',
              border: '1px solid rgba(217, 83, 79, 0.3)',
              color: 'var(--danger)',
              fontSize: '0.84rem',
              fontWeight: 600,
              marginBottom: 14,
            }}
          >
            {errorBanner}
          </div>
        )}

        {step === 'phone' ? (
          <form onSubmit={handleSendOtp} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div>
              <label className="field-label">Indian Mobile Number</label>
              <div style={{ display: 'flex', gap: 8 }}>
                <div
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '0 12px',
                    borderRadius: 10,
                    background: 'var(--ivory)',
                    border: '1px solid var(--border-strong)',
                    fontWeight: 700,
                    fontSize: '0.92rem',
                    color: 'var(--olive)',
                    flexShrink: 0,
                  }}
                >
                  <Phone size={15} color="var(--sage-dark)" /> +91
                </div>
                <input
                  className="input"
                  type="tel"
                  inputMode="numeric"
                  maxLength={10}
                  required
                  placeholder="9876543210"
                  value={phoneDigits}
                  onChange={(e) => setPhoneDigits(e.target.value.replace(/\D/g, '').slice(0, 10))}
                />
              </div>
            </div>

            <button
              className="btn btn-primary"
              type="submit"
              disabled={loading || !widgetConfig.configured}
            >
              <ShieldCheck size={16} /> {loading ? 'Sending SMS OTP...' : 'Send OTP'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyOtp} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div>
              <label className="field-label">Enter SMS OTP</label>
              <input
                className="input"
                type="text"
                inputMode="numeric"
                maxLength={6}
                required
                placeholder="• • • • • •"
                style={{
                  textAlign: 'center',
                  fontSize: '1.35rem',
                  letterSpacing: '0.35em',
                  fontWeight: 700,
                }}
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              />
            </div>

            <button className="btn btn-primary" type="submit" disabled={loading || otp.length < 4}>
              <CheckCircle2 size={16} /> {loading ? 'Verifying with MSG91...' : 'Verify & Continue'}
            </button>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  setStep('phone')
                  setErrorBanner(null)
                  setOtp('')
                }}
                disabled={loading}
              >
                <ArrowLeft size={14} /> Change number
              </button>

              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={handleResendOtp}
                disabled={loading || cooldown > 0}
              >
                <RefreshCw size={13} />{' '}
                {cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend OTP'}
              </button>
            </div>
          </form>
        )}

        <div
          style={{
            marginTop: 20,
            paddingTop: 16,
            borderTop: '1px dashed var(--border-strong)',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
          }}
        >
          <p style={{ fontSize: '0.78rem', color: 'var(--olive-muted)', textAlign: 'center' }}>
            Testing or evaluating? Start an instant isolated session:
          </p>
          <button
            type="button"
            className="btn btn-lavender"
            onClick={handleQuickDemo}
            disabled={loading}
          >
            <Sparkles size={16} /> Launch Instant Demo Session
          </button>
        </div>
      </div>
    </div>
  )
}
