import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  MapPin,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Store,
  Tag,
  Trash2,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import type { Cart, CartRestaurantGroup, Order, OrderPreview, OrderRestaurantGroup } from '../types/api'
import { formatINR, getDishImage } from '../utils/cuisineVisuals'
import { FoodImage } from './FoodImage'

interface CartPanelProps {
  token: string
  cart: Cart | null
  openMobile: boolean
  onCloseMobile: () => void
  onCartChanged: (cart: Cart) => void
  onOrderPlaced: (order: Order) => void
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
  const [checkoutOpen, setCheckoutOpen] = useState(false)
  const [orderNotes, setOrderNotes] = useState('')
  const [highValueConfirmed, setHighValueConfirmed] = useState(false)
  const [placedOrder, setPlacedOrder] = useState<Order | null>(null)
  const [busy, setBusy] = useState(false)

  const itemCount = cart?.item_count ?? 0

  const cartGroups: CartRestaurantGroup[] = (() => {
    if (!cart || cart.items.length === 0) return []
    if (cart.restaurant_groups && cart.restaurant_groups.length > 0) {
      return cart.restaurant_groups
    }
    const grouped = new Map<string, CartRestaurantGroup>()
    for (const item of cart.items) {
      const rid = item.restaurant_id || cart.restaurant_id || 'restaurant'
      const rname = item.restaurant_name || cart.restaurant_name || rid
      const existing = grouped.get(rid)
      if (existing) {
        existing.item_count += item.quantity
        existing.subtotal += item.line_total
        existing.items.push(item)
      } else {
        grouped.set(rid, {
          restaurant_id: rid,
          restaurant_name: rname,
          cuisine: item.restaurant_cuisine || null,
          is_open: item.restaurant_is_open ?? cart.restaurant_is_open ?? true,
          item_count: item.quantity,
          subtotal: item.line_total,
          items: [item],
        })
      }
    }
    return Array.from(grouped.values())
  })()

  const hasClosedRestaurant = cartGroups.some((g) => !g.is_open)

  const previewGroups: OrderRestaurantGroup[] = (() => {
    if (!preview) return []
    if (preview.restaurant_groups && preview.restaurant_groups.length > 0) {
      return preview.restaurant_groups
    }
    return [
      {
        restaurant_id: preview.restaurant_id,
        restaurant_name: preview.restaurant_name,
        item_count: preview.items.reduce((acc, it) => acc + it.quantity, 0),
        subtotal: preview.subtotal,
        items: preview.items,
      },
    ]
  })()

  // Invalidate any cached promo/preview totals whenever cart contents change
  // — live subtotal/GST/delivery/total now come directly from backend CartResponse
  // so Add/Qty/Remove clicks make ONE network request instead of TWO!
  useEffect(() => {
    setPreview(null)
    setHighValueConfirmed(false)
  }, [cart?.subtotal, cart?.item_count, cart?.restaurant_count])

  const handleQty = async (dishId: string, nextQty: number) => {
    setBusy(true)
    try {
      const updated = await api.updateCartItem(token, dishId, nextQty)
      onCartChanged(updated)
      setHighValueConfirmed(false)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update quantity', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleRemove = async (dishId: string, dishName: string) => {
    setBusy(true)
    try {
      const updated = await api.removeCartItem(token, dishId)
      onCartChanged(updated)
      notify(`Removed ${dishName}`)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to remove item', 'error')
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
      setOrderNotes('')
      setCheckoutOpen(false)
      setHighValueConfirmed(false)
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
      const res = await api.previewOrder(token, code, false)
      setPreview(res)
      setAppliedPromo(code)
      setHighValueConfirmed(false)
      notify(`Promo ${code} applied!`)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Invalid promo code', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleOpenCheckout = async () => {
    if (!cart || cart.items.length === 0) return
    setBusy(true)
    setHighValueConfirmed(false)
    try {
      const freshPreview = await api.previewOrder(token, appliedPromo, true)
      setPreview(freshPreview)
      setCheckoutOpen(true)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not load order preview', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmPlaceOrder = async () => {
    if (!preview) return
    if (!preview.confirmation_id) {
      notify('Order preview token missing. Please refresh the preview.', 'error')
      return
    }
    if (preview.requires_high_value_confirmation && !highValueConfirmed) {
      notify('Please confirm the high-value order checkbox first.', 'error')
      return
    }
    setBusy(true)
    try {
      const order = await api.confirmOrder(token, {
        confirmation_id: preview.confirmation_id!,
        notes: orderNotes.trim() || undefined,
        confirm_high_value: Boolean(preview.requires_high_value_confirmation && highValueConfirmed),
      })
      const emptyCart = await api.getCart(token)
      onCartChanged(emptyCart)
      setAppliedPromo(undefined)
      setPromoInput('')
      setOrderNotes('')
      setHighValueConfirmed(false)
      setCheckoutOpen(false)
      setPlacedOrder(order)
      notify(`Order confirmed! Total ${formatINR(order.total_amount)}`)
      onOrderPlaced(order)
      onCloseMobile()
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to place order', 'error')
    } finally {
      setBusy(false)
    }
  }

  const needsHighValueAck = Boolean(preview?.requires_high_value_confirmation)

  return (
    <>
      <aside className={`cart-rail ${openMobile ? 'open' : ''}`} aria-label="Shopping cart">
        <div className="cart-card">
          <div className="cart-sheet-handle" />
          <div className="cart-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
              <div className="cart-icon-badge">
                <ShoppingBag size={18} />
              </div>
              <div style={{ minWidth: 0 }}>
                <h3 style={{ fontSize: '1.02rem' }}>Your Order</h3>
                <p
                  style={{
                    fontSize: '0.75rem',
                    color: 'var(--text-secondary)',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {cartGroups.length > 1
                    ? `${cartGroups.length} kitchens · ${itemCount} items`
                    : cartGroups.length === 1
                      ? cartGroups[0].restaurant_name
                      : itemCount > 0
                        ? `${itemCount} item${itemCount > 1 ? 's' : ''}`
                        : 'Fresh basket ready'}
                </p>
              </div>
            </div>

            <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
              {itemCount > 0 && (
                <button
                  className="icon-btn"
                  onClick={handleClear}
                  disabled={busy}
                  title="Clear cart"
                  aria-label="Clear cart"
                >
                  <Trash2 size={15} />
                </button>
              )}
              {openMobile && (
                <button className="icon-btn" onClick={onCloseMobile} aria-label="Close cart">
                  <X size={16} />
                </button>
              )}
            </div>
          </div>

          <div className="cart-items-scroll">
            {!cart || cart.items.length === 0 ? (
              <div className="empty-cart-box">
                <div
                  style={{
                    width: 80,
                    height: 80,
                    borderRadius: '50%',
                    background: 'var(--accent-soft)',
                    border: '2px dashed rgba(242, 169, 0, 0.45)',
                    display: 'grid',
                    placeItems: 'center',
                    fontSize: '2.1rem',
                  }}
                  aria-hidden="true"
                >
                  🍽️
                </div>
                <h4 style={{ fontSize: '1rem', marginTop: 4 }}>Your cart is empty</h4>
                <p style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', maxWidth: 230 }}>
                  Pick dishes from popular kitchens or ask Twiggy Genie to build a meal within your budget.
                </p>
              </div>
            ) : (
              cartGroups.map((group) => (
                <div key={group.restaurant_id} className="cart-rest-group">
                  <div className="cart-rest-header">
                    <div style={{ minWidth: 0 }}>
                      <div className="cart-rest-title">
                        <Store size={13} color="var(--accent-strong)" />
                        <span>{group.restaurant_name}</span>
                        {!group.is_open && (
                          <span className="pill pill-danger" style={{ fontSize: '0.62rem', padding: '1px 6px' }}>
                            Closed
                          </span>
                        )}
                      </div>
                      <div className="cart-rest-meta">
                        {group.cuisine ? `${group.cuisine} · ` : ''}
                        {group.item_count} item{group.item_count > 1 ? 's' : ''}
                      </div>
                    </div>
                    <span className="cart-rest-subtotal">{formatINR(group.subtotal)}</span>
                  </div>

                  {group.items.map((item) => (
                    <div key={item.id} className="cart-item-row">
                      <div className="cart-item-thumb">
                        <FoodImage src={getDishImage(item.dish_name)} alt={item.dish_name} />
                      </div>
                      <div className="cart-item-meta">
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <span
                            className={`diet-dot ${item.veg_type}`}
                            title={item.veg_type}
                            aria-label={item.veg_type}
                          />
                          <span className="cart-item-title">{item.dish_name}</span>
                        </div>
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                          {formatINR(item.unit_price)} each
                        </div>
                        <div className="cart-item-controls">
                          <div className="qty-stepper">
                            <button
                              className="qty-btn"
                              onClick={() => handleQty(item.dish_id, item.quantity - 1)}
                              disabled={busy}
                              aria-label={`Decrease ${item.dish_name}`}
                            >
                              <Minus size={11} />
                            </button>
                            <span
                              style={{
                                fontSize: '0.8rem',
                                fontWeight: 800,
                                minWidth: 16,
                                textAlign: 'center',
                              }}
                            >
                              {item.quantity}
                            </span>
                            <button
                              className="qty-btn"
                              onClick={() => handleQty(item.dish_id, item.quantity + 1)}
                              disabled={busy}
                              aria-label={`Increase ${item.dish_name}`}
                            >
                              <Plus size={11} />
                            </button>
                          </div>

                          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <strong style={{ fontSize: '0.85rem', fontFamily: 'var(--font-display)' }}>
                              {formatINR(item.line_total)}
                            </strong>
                            <button
                              className="cart-remove-btn"
                              onClick={() => handleRemove(item.dish_id, item.dish_name)}
                              disabled={busy}
                              title={`Remove ${item.dish_name}`}
                              aria-label={`Remove ${item.dish_name}`}
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ))
            )}
          </div>

          {cart && cart.items.length > 0 && (
            <div className="cart-footer">
              {/* Promo Code */}
              <div style={{ display: 'flex', gap: 6 }}>
                <div style={{ position: 'relative', flex: 1 }}>
                  <input
                    className="input"
                    style={{ padding: '8px 10px', fontSize: '0.8rem' }}
                    placeholder="Promo code (e.g. TWIGGY10)"
                    value={promoInput}
                    onChange={(e) => setPromoInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        handleApplyPromo()
                      }
                    }}
                  />
                </div>
                <button
                  className="btn btn-subtle btn-sm"
                  onClick={handleApplyPromo}
                  disabled={busy}
                >
                  <Tag size={13} /> Apply
                </button>
              </div>

              {preview ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                  <div className="price-row">
                    <span>Subtotal</span>
                    <span>{formatINR(preview.subtotal)}</span>
                  </div>
                  <div className="price-row">
                    <span>GST (5%)</span>
                    <span>{formatINR(preview.tax_amount)}</span>
                  </div>
                  <div className="price-row">
                    <span>Delivery Fee</span>
                    <span>
                      {preview.delivery_fee === 0 ? (
                        <strong style={{ color: 'var(--green)' }}>FREE</strong>
                      ) : (
                        formatINR(preview.delivery_fee)
                      )}
                    </span>
                  </div>
                  {preview.discount_amount > 0 && (
                    <div className="price-row" style={{ color: 'var(--green-dark)', fontWeight: 700 }}>
                      <span>Discount ({preview.promo_code_applied})</span>
                      <span>-{formatINR(preview.discount_amount)}</span>
                    </div>
                  )}
                  <div className="price-row total">
                    <span>To Pay</span>
                    <span>{formatINR(preview.total_amount)}</span>
                  </div>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: '0.75rem',
                      color: 'var(--accent-ink)',
                      background: 'var(--accent-soft)',
                      padding: '6px 10px',
                      borderRadius: 9,
                      marginTop: 2,
                      fontWeight: 600,
                    }}
                  >
                    <Clock size={13} /> ETA ~{preview.estimated_delivery_minutes} mins ·{' '}
                    {preview.delivery_city}
                  </div>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                  <div className="price-row">
                    <span>Subtotal</span>
                    <span>{formatINR(cart.subtotal)}</span>
                  </div>
                  <div className="price-row">
                    <span>GST (5%)</span>
                    <span>{formatINR(cart.estimated_tax ?? 0)}</span>
                  </div>
                  <div className="price-row">
                    <span>Delivery Fee</span>
                    <span>
                      {(cart.estimated_delivery_fee ?? 0) === 0 ? (
                        <strong style={{ color: 'var(--green)' }}>FREE</strong>
                      ) : (
                        formatINR(cart.estimated_delivery_fee ?? 0)
                      )}
                    </span>
                  </div>
                  <div className="price-row total">
                    <span>Est. Total</span>
                    <span>{formatINR(cart.estimated_total ?? cart.subtotal)}</span>
                  </div>
                </div>
              )}

              {preview?.exceeds_user_budget && (
                <div className="cart-warning-box">
                  <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
                  <span>
                    Exceeds your default budget ({formatINR(preview.user_budget ?? 0)}). You will be
                    asked to confirm before placing.
                  </span>
                </div>
              )}

              {hasClosedRestaurant && (
                <div className="cart-warning-box" style={{ background: 'var(--danger-soft)', borderColor: 'rgba(217,70,62,0.35)', color: 'var(--danger)' }}>
                  <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
                  <span>One or more restaurants in your cart are closed. Remove those items to check out.</span>
                </div>
              )}

              <button
                className="btn btn-primary btn-pill"
                style={{ width: '100%', padding: '12px 16px', fontSize: '0.92rem' }}
                onClick={handleOpenCheckout}
                disabled={busy || hasClosedRestaurant}
              >
                <ShieldCheck size={17} /> Review & Checkout
                {preview
                  ? ` · ${formatINR(preview.total_amount)}`
                  : cart.estimated_total
                    ? ` · ${formatINR(cart.estimated_total)}`
                    : ''}
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Explicit Order Preview & Confirmation Modal */}
      {checkoutOpen && preview && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="checkout-modal-title"
        >
          <div className="modal-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
              <div>
                <h2 id="checkout-modal-title" style={{ fontSize: '1.22rem' }}>
                  Review Order Summary
                </h2>
                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 2 }}>
                  From{' '}
                  <strong>
                    {previewGroups.length > 1
                      ? `${previewGroups.length} kitchens (${previewGroups.map((g) => g.restaurant_name).join(', ')})`
                      : preview.restaurant_name}
                  </strong>{' '}
                  · Verified server pricing
                </p>
              </div>
              <button className="icon-btn" onClick={() => setCheckoutOpen(false)} aria-label="Close review">
                <X size={16} />
              </button>
            </div>

            <div
              style={{
                background: 'var(--bg)',
                border: '1px solid var(--border)',
                borderRadius: 12,
                padding: '12px 14px',
                display: 'flex',
                flexDirection: 'column',
                gap: 8,
              }}
            >
              {previewGroups.map((group) => (
                <div key={group.restaurant_id} className="order-rest-group-box">
                  <div className="order-rest-group-head">
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                      <Store size={13} color="var(--accent-strong)" />
                      {group.restaurant_name}
                      {group.cuisine ? (
                        <small style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                          · {group.cuisine}
                        </small>
                      ) : null}
                    </span>
                    <span>{formatINR(group.subtotal)}</span>
                  </div>
                  {group.items.map((line) => (
                    <div
                      key={line.dish_id}
                      style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.84rem' }}
                    >
                      <span>
                        {line.quantity} × {line.dish_name}{' '}
                        <small style={{ color: 'var(--text-secondary)' }}>
                          ({formatINR(line.unit_price)} ea)
                        </small>
                      </span>
                      <strong>{formatINR(line.line_total)}</strong>
                    </div>
                  ))}
                </div>
              ))}
              <div
                style={{
                  borderTop: '1px dashed var(--border-strong)',
                  paddingTop: 8,
                  marginTop: 4,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 4,
                }}
              >
                <div className="price-row">
                  <span>Subtotal</span>
                  <span>{formatINR(preview.subtotal)}</span>
                </div>
                <div className="price-row">
                  <span>GST</span>
                  <span>{formatINR(preview.tax_amount)}</span>
                </div>
                <div className="price-row">
                  <span>Delivery Fee</span>
                  <span>{preview.delivery_fee === 0 ? 'FREE' : formatINR(preview.delivery_fee)}</span>
                </div>
                {preview.discount_amount > 0 && (
                  <div className="price-row" style={{ color: 'var(--green-dark)', fontWeight: 700 }}>
                    <span>Promo ({preview.promo_code_applied})</span>
                    <span>-{formatINR(preview.discount_amount)}</span>
                  </div>
                )}
                <div className="price-row total">
                  <span>Final Payable Amount</span>
                  <span>{formatINR(preview.total_amount)}</span>
                </div>
              </div>
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                fontSize: '0.82rem',
                color: 'var(--text-secondary)',
                background: 'var(--surface-subtle)',
                border: '1px solid var(--border)',
                borderRadius: 10,
                padding: '9px 12px',
              }}
            >
              <MapPin size={15} color="var(--accent-strong)" style={{ flexShrink: 0 }} />
              <span>
                {preview.delivery_address || 'City default delivery'} ·{' '}
                <strong>{preview.delivery_city}</strong> (~{preview.estimated_delivery_minutes} mins)
              </span>
            </div>

            {preview.confirmation_id && (
              <div
                style={{
                  fontSize: '0.72rem',
                  color: 'var(--text-secondary)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  gap: 8,
                  padding: '0 2px',
                  flexWrap: 'wrap',
                }}
              >
                <span>
                  Verification Token: <code>{preview.confirmation_id.slice(0, 14)}…</code>
                </span>
                {preview.expires_at && (
                  <span>
                    Expires {new Date(preview.expires_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </span>
                )}
              </div>
            )}

            <div>
              <label className="field-label" htmlFor="checkout-notes">
                Kitchen / Delivery Notes (optional)
              </label>
              <input
                id="checkout-notes"
                className="input"
                placeholder="e.g., Less spicy, ring bell twice"
                value={orderNotes}
                onChange={(e) => setOrderNotes(e.target.value)}
                maxLength={500}
              />
            </div>

            {(preview.budget_warnings && preview.budget_warnings.length > 0) ||
            needsHighValueAck ? (
              <div className="cart-warning-box" style={{ flexDirection: 'column', gap: 8 }}>
                <div style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                  <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
                  <div>
                    <strong>Confirmation Check</strong>
                    {preview.budget_warnings?.map((w, i) => (
                      <div key={i} style={{ marginTop: 2 }}>
                        {w}
                      </div>
                    ))}
                  </div>
                </div>
                {needsHighValueAck && (
                  <label
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      fontWeight: 700,
                      cursor: 'pointer',
                      paddingTop: 4,
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={highValueConfirmed}
                      onChange={(e) => setHighValueConfirmed(e.target.checked)}
                    />
                    I explicitly confirm placing this high-value order of{' '}
                    {formatINR(preview.total_amount)}.
                  </label>
                )}
              </div>
            ) : null}

            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
              <button
                className="btn btn-danger-soft btn-pill"
                onClick={() => setCheckoutOpen(false)}
                disabled={busy}
              >
                Cancel Order
              </button>
              <button
                className="btn btn-primary btn-pill"
                onClick={handleConfirmPlaceOrder}
                disabled={busy || !preview.confirmation_id || (needsHighValueAck && !highValueConfirmed)}
              >
                <CheckCircle2 size={16} />{' '}
                {busy ? 'Placing Order...' : `Confirm Order · ${formatINR(preview.total_amount)}`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Order Placed Confirmation Modal */}
      {placedOrder && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div className="modal-card" style={{ textAlign: 'center', alignItems: 'center' }}>
            <div
              style={{
                width: 60,
                height: 60,
                borderRadius: '50%',
                background: 'var(--green-soft)',
                color: 'var(--green)',
                display: 'grid',
                placeItems: 'center',
              }}
            >
              <CheckCircle2 size={32} />
            </div>
            <h2 style={{ fontSize: '1.3rem' }}>Order Confirmed!</h2>
            <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              Order <strong>#{placedOrder.id.slice(0, 8)}</strong> has been placed for{' '}
              <strong>{formatINR(placedOrder.total_amount)}</strong>. Estimated delivery in ~
              {placedOrder.estimated_delivery_minutes} mins.
            </p>
            <button
              className="btn btn-primary btn-pill"
              onClick={() => setPlacedOrder(null)}
              style={{ minWidth: 160 }}
            >
              Track My Order
            </button>
          </div>
        </div>
      )}
    </>
  )
}
