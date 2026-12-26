import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  Clock,
  Minus,
  Plus,
  ShoppingBag,
  Sparkles,
  Tag,
  Trash2,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import type { Cart, OrderPreview } from '../types/api'
import { formatINR } from '../utils/cuisineVisuals'

interface CartPanelProps {
  token: string
  cart: Cart | null
  openMobile: boolean
  onCloseMobile: () => void
  onCartChanged: (cart: Cart) => void
  onOrderPlaced: () => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

export function CartPanel({
  token,
  cart,
  openMobile,
  onCloseMobile,
  onCartChanged,
  onOrderPlaced,
  notify,
}: CartPanelProps) {
  const [promoInput, setPromoInput] = useState('')
  const [appliedPromo, setAppliedPromo] = useState<string | undefined>(undefined)
  const [preview, setPreview] = useState<OrderPreview | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)

  const itemCount = cart?.item_count ?? 0

  useEffect(() => {
    if (!cart || cart.items.length === 0) {
      setPreview(null)
      setConfirming(false)
      return
    }
    let cancelled = false
    api
      .previewOrder(token, appliedPromo)
      .then((res) => {
        if (!cancelled) setPreview(res)
      })
      .catch(() => {
        if (!cancelled) setPreview(null)
      })
    return () => {
      cancelled = true
    }
  }, [token, cart?.subtotal, cart?.item_count, appliedPromo])

  const handleQty = async (dishId: string, nextQty: number) => {
    setBusy(true)
    try {
      const updated = await api.updateCartItem(token, dishId, nextQty)
      onCartChanged(updated)
      setConfirming(false)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update cart', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleClear = async () => {
    setBusy(true)
    try {
      const cleared = await api.clearCart(token)
      onCartChanged(cleared)
      setAppliedPromo(undefined)
      setPromoInput('')
      setConfirming(false)
      notify('Cart cleared')
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to clear cart', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleApplyPromo = async () => {
    const code = promoInput.trim().toUpperCase()
    if (!code) {
      setAppliedPromo(undefined)
      return
    }
    setBusy(true)
    try {
      const res = await api.previewOrder(token, code)
      setPreview(res)
      setAppliedPromo(code)
      notify(`Promo ${code} applied!`)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Invalid promo code', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handlePlaceOrder = async () => {
    setBusy(true)
    try {
      const order = await api.placeOrder(token, {
        promo_code: appliedPromo,
        confirm_high_value: Boolean(preview?.requires_high_value_confirmation),
      })
      const emptyCart = await api.getCart(token)
      onCartChanged(emptyCart)
      setAppliedPromo(undefined)
      setPromoInput('')
      setConfirming(false)
      notify(`Order placed! Total ${formatINR(order.total_amount)}`)
      onOrderPlaced()
      onCloseMobile()
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to place order', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <aside className={`cart-rail ${openMobile ? 'open' : ''}`}>
      <div className="cart-card">
        <div className="cart-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 10,
                background: 'var(--coral-soft)',
                color: 'var(--coral)',
                display: 'grid',
                placeItems: 'center',
              }}
            >
              <ShoppingBag size={18} />
            </div>
            <div>
              <h3 style={{ fontSize: '1rem' }}>Live Cart</h3>
              <p style={{ fontSize: '0.76rem', color: 'var(--olive-muted)' }}>
                {cart?.restaurant_name
                  ? cart.restaurant_name
                  : itemCount > 0
                    ? `${itemCount} items`
                    : 'No items yet'}
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', gap: 6 }}>
            {itemCount > 0 && (
              <button
                className="btn btn-ghost btn-sm"
                onClick={handleClear}
                disabled={busy}
                title="Clear cart"
                aria-label="Clear cart"
              >
                <Trash2 size={14} />
              </button>
            )}
            <button
              className="btn btn-ghost btn-sm"
              onClick={onCloseMobile}
              style={{ display: openMobile ? 'inline-flex' : 'none' }}
              aria-label="Close cart"
            >
              <X size={15} />
            </button>
          </div>
        </div>

        <div className="cart-items-scroll">
          {!cart || cart.items.length === 0 ? (
            <div
              style={{
                margin: 'auto',
                textAlign: 'center',
                padding: '28px 14px',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 10,
              }}
            >
              <div
                style={{
                  width: 56,
                  height: 56,
                  borderRadius: 18,
                  background: 'var(--butter-soft)',
                  display: 'grid',
                  placeItems: 'center',
                  fontSize: '1.6rem',
                }}
              >
                🧺
              </div>
              <h4 style={{ fontSize: '0.96rem' }}>Your basket is empty</h4>
              <p style={{ fontSize: '0.82rem', color: 'var(--olive-muted)' }}>
                Browse restaurants or ask Genie AI to build a meal matching your diet and
                budget.
              </p>
            </div>
          ) : (
            cart.items.map((item) => (
              <div key={item.id} className="cart-item-row">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div
                    style={{
                      fontWeight: 600,
                      fontSize: '0.86rem',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {item.dish_name}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--olive-muted)' }}>
                    {formatINR(item.unit_price)} × {item.quantity} ={' '}
                    <strong style={{ color: 'var(--olive)' }}>
                      {formatINR(item.line_total)}
                    </strong>
                  </div>
                </div>
                <div className="qty-stepper">
                  <button
                    className="qty-btn"
                    onClick={() => handleQty(item.dish_id, item.quantity - 1)}
                    disabled={busy}
                    aria-label={`Decrease ${item.dish_name}`}
                  >
                    <Minus size={12} />
                  </button>
                  <span style={{ fontSize: '0.84rem', fontWeight: 700, minWidth: 16, textAlign: 'center' }}>
                    {item.quantity}
                  </span>
                  <button
                    className="qty-btn"
                    onClick={() => handleQty(item.dish_id, item.quantity + 1)}
                    disabled={busy}
                    aria-label={`Increase ${item.dish_name}`}
                  >
                    <Plus size={12} />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {cart && cart.items.length > 0 && (
          <div className="cart-footer">
            <div style={{ display: 'flex', gap: 6 }}>
              <div style={{ position: 'relative', flex: 1 }}>
                <input
                  className="input"
                  style={{ padding: '7px 10px', fontSize: '0.8rem' }}
                  placeholder="Promo: TWIGGY10 or FIRST50"
                  value={promoInput}
                  onChange={(e) => setPromoInput(e.target.value)}
                />
              </div>
              <button
                className="btn btn-ghost btn-sm"
                onClick={handleApplyPromo}
                disabled={busy}
              >
                <Tag size={13} /> Apply
              </button>
            </div>

            {preview && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                <div className="price-row">
                  <span>Subtotal</span>
                  <span>{formatINR(preview.subtotal)}</span>
                </div>
                <div className="price-row">
                  <span>Delivery Fee</span>
                  <span>
                    {preview.delivery_fee === 0 ? (
                      <span style={{ color: 'var(--sage-dark)', fontWeight: 700 }}>FREE</span>
                    ) : (
                      formatINR(preview.delivery_fee)
                    )}
                  </span>
                </div>
                <div className="price-row">
                  <span>GST (5%)</span>
                  <span>{formatINR(preview.tax_amount)}</span>
                </div>
                {preview.discount_amount > 0 && (
                  <div className="price-row" style={{ color: 'var(--sage-dark)' }}>
                    <span>Promo ({preview.promo_code_applied})</span>
                    <span>-{formatINR(preview.discount_amount)}</span>
                  </div>
                )}
                <div className="price-row total">
                  <span>Total</span>
                  <span>{formatINR(preview.total_amount)}</span>
                </div>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    fontSize: '0.76rem',
                    color: 'var(--olive-muted)',
                    background: 'var(--butter-soft)',
                    padding: '6px 10px',
                    borderRadius: 8,
                    marginTop: 2,
                  }}
                >
                  <Clock size={13} /> Estimated delivery: ~{preview.estimated_delivery_minutes}{' '}
                  mins
                </div>
              </div>
            )}

            {!confirming ? (
              <button
                className="btn btn-primary"
                style={{ width: '100%' }}
                onClick={() => setConfirming(true)}
                disabled={busy || !preview}
              >
                <Sparkles size={16} /> Review & Checkout
              </button>
            ) : (
              <div
                style={{
                  background: 'var(--sage-soft)',
                  border: '1px solid rgba(120, 155, 118, 0.35)',
                  borderRadius: 12,
                  padding: 10,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 8,
                }}
              >
                <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--olive)' }}>
                  Confirm order for {preview ? formatINR(preview.total_amount) : ''}?
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    className="btn btn-primary btn-sm"
                    style={{ flex: 1 }}
                    onClick={handlePlaceOrder}
                    disabled={busy}
                  >
                    <CheckCircle2 size={14} /> Confirm Order
                  </button>
                  <button
                    className="btn btn-ghost btn-sm"
                    onClick={() => setConfirming(false)}
                    disabled={busy}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  )
}
