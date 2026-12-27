import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  Check,
  ChefHat,
  ChevronDown,
  ChevronUp,
  Clock,
  FastForward,
  MapPin,
  PackageCheck,
  ReceiptText,
  RefreshCw,
  RotateCcw,
  Store,
  Truck,
  X,
  XCircle,
} from 'lucide-react'
import { api } from '../api/client'
import { isDifferentRestaurantError } from '../components/ReplaceCartModal'
import type { Cart, Order, OrderStatus, Restaurant } from '../types/api'
import { formatINR } from '../utils/cuisineVisuals'

interface OrdersPageProps {
  token: string
  orders: Order[]
  loadingOrders: boolean
  ordersError: string | null
  cart: Cart | null
  restaurants: Restaurant[]
  onRefreshOrders: () => Promise<void>
  onCartUpdated: (cart: Cart) => void
  onOpenCartDrawer: () => void
  onBrowseRestaurants: () => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

type OrderFilter = 'all' | 'active' | 'past'

const STEPS: { key: OrderStatus; label: string; icon: typeof Check }[] = [
  { key: 'pending', label: 'Placed', icon: Clock },
  { key: 'confirmed', label: 'Confirmed', icon: Check },
  { key: 'preparing', label: 'Preparing', icon: ChefHat },
  { key: 'out_for_delivery', label: 'On the Way', icon: Truck },
  { key: 'delivered', label: 'Delivered', icon: PackageCheck },
]

const NEXT_STATUS: Partial<Record<OrderStatus, OrderStatus>> = {
  pending: 'confirmed',
  confirmed: 'preparing',
  preparing: 'out_for_delivery',
  out_for_delivery: 'delivered',
}

function statusPillClass(status: OrderStatus): string {
  switch (status) {
    case 'delivered':
      return 'pill-green'
    case 'cancelled':
      return 'pill-danger'
    case 'out_for_delivery':
      return 'pill-accent'
    case 'preparing':
      return 'pill-amber'
    default:
      return 'pill-neutral'
  }
}

function isActiveOrder(status: OrderStatus): boolean {
  return status !== 'delivered' && status !== 'cancelled'
}

function getCancelDisabledReason(status: OrderStatus): string | null {
  switch (status) {
    case 'pending':
    case 'confirmed':
      return null
    case 'preparing':
      return 'Kitchen has already started preparing this order.'
    case 'out_for_delivery':
      return 'Order is already out for delivery and cannot be cancelled.'
    case 'delivered':
      return 'Delivered orders cannot be cancelled.'
    case 'cancelled':
      return 'This order has already been cancelled.'
  }
}

export function OrdersPage({
  token,
  orders,
  loadingOrders,
  ordersError,
  cart,
  restaurants,
  onRefreshOrders,
  onCartUpdated,
  onOpenCartDrawer,
  onBrowseRestaurants,
  notify,
}: OrdersPageProps) {
  const [filter, setFilter] = useState<OrderFilter>('all')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [detailCache, setDetailCache] = useState<Record<string, Order>>({})
  const [detailLoadingId, setDetailLoadingId] = useState<string | null>(null)
  const [detailError, setDetailError] = useState<Record<string, string>>({})
  const [conflictOrder, setConflictOrder] = useState<Order | null>(null)
  const [cancelTarget, setCancelTarget] = useState<Order | null>(null)
  const [cancelNote, setCancelNote] = useState('')
  const [reorderNotice, setReorderNotice] = useState<{
    orderId: string
    restaurantName: string
    addedCount: number
    warnings: string[]
    skipped: { dish_name: string; reason: string }[]
    priceChanges: { dish_name: string; previous_price: number; current_price: number }[]
  } | null>(null)

  const restaurantMap = useMemo(
    () => new Map(restaurants.map((r) => [r.id, r])),
    [restaurants],
  )

  const getRestaurantName = (order: Order): string => {
    return (
      order.restaurant_name ||
      restaurantMap.get(order.restaurant_id)?.name ||
      `Restaurant ${order.restaurant_id}`
    )
  }

  const activeOrdersCount = useMemo(
    () => orders.filter((o) => isActiveOrder(o.status)).length,
    [orders],
  )
  const pastOrdersCount = orders.length - activeOrdersCount

  const visibleOrders = useMemo(() => {
    if (filter === 'active') return orders.filter((o) => isActiveOrder(o.status))
    if (filter === 'past') return orders.filter((o) => !isActiveOrder(o.status))
    return orders
  }, [orders, filter])

  const loadOrderDetails = async (orderId: string) => {
    setDetailLoadingId(orderId)
    setDetailError((prev) => {
      const next = { ...prev }
      delete next[orderId]
      return next
    })
    try {
      const fresh = await api.getOrder(token, orderId)
      setDetailCache((prev) => ({ ...prev, [orderId]: fresh }))
    } catch (err) {
      setDetailError((prev) => ({
        ...prev,
        [orderId]: err instanceof Error ? err.message : 'Could not load order details.',
      }))
    } finally {
      setDetailLoadingId(null)
    }
  }

  const handleToggleDetails = async (orderId: string) => {
    if (expandedId === orderId) {
      setExpandedId(null)
      return
    }
    setExpandedId(orderId)
    await loadOrderDetails(orderId)
  }

  const handleAdvance = async (order: Order) => {
    const next = NEXT_STATUS[order.status]
    if (!next) return
    setBusyId(order.id)
    try {
      const updated = await api.updateOrderStatus(
        token,
        order.id,
        next,
        `Simulated transition to ${next}`,
      )
      setDetailCache((prev) => ({ ...prev, [order.id]: updated }))
      await onRefreshOrders()
      notify(`Order moved to ${next.replace(/_/g, ' ')}`)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Status update failed', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const openCancelDialog = (order: Order) => {
    setCancelTarget(order)
    setCancelNote('')
  }

  const handleConfirmCancel = async () => {
    if (!cancelTarget) return
    const target = cancelTarget
    const reason = cancelNote.trim() || 'Cancelled from dashboard'
    setBusyId(target.id)
    try {
      const updated = await api.cancelOrder(token, target.id, reason)
      setDetailCache((prev) => ({ ...prev, [target.id]: updated }))
      setCancelTarget(null)
      setCancelNote('')
      await onRefreshOrders()
      notify(`Order #${target.id.slice(0, 8)} from ${getRestaurantName(target)} cancelled.`)
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Could not cancel order'
      notify(message, 'error')
      setCancelTarget(null)
      setCancelNote('')
      await onRefreshOrders()
    } finally {
      setBusyId(null)
    }
  }

  const executeReorder = async (order: Order, replaceExistingCart: boolean) => {
    setBusyId(order.id)
    setReorderNotice(null)
    try {
      const res = await api.reorderOrder(token, order.id, replaceExistingCart)
      setConflictOrder(null)
      onCartUpdated(res.cart)
      const restName = res.restaurant_name || getRestaurantName(order)

      if (
        res.skipped_items.length ||
        res.price_changes.length ||
        res.warnings.length ||
        res.added_items.length === 0
      ) {
        setReorderNotice({
          orderId: order.id,
          restaurantName: restName,
          addedCount: res.added_items.length,
          warnings: res.warnings,
          skipped: res.skipped_items,
          priceChanges: res.price_changes,
        })
      }

      notify(
        res.added_items.length
          ? `Added ${res.added_items.length} dish(es) from ${restName} to cart — review before placing.`
          : `No items from ${restName} could be added right now.`,
        res.added_items.length ? 'success' : 'error',
      )

      if (res.added_items.length) {
        onOpenCartDrawer()
      }
    } catch (err) {
      if (!replaceExistingCart && isDifferentRestaurantError(err)) {
        setConflictOrder(order)
      } else {
        notify(err instanceof Error ? err.message : 'Could not reorder meal', 'error')
      }
    } finally {
      setBusyId(null)
    }
  }

  const currentCartRestName =
    cart?.restaurant_name ||
    (cart?.restaurant_id ? restaurantMap.get(cart.restaurant_id)?.name : null) ||
    cart?.restaurant_id ||
    'another restaurant'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 12,
          flexWrap: 'wrap',
        }}
      >
        <div>
          <h1 style={{ fontSize: '1.5rem' }}>Order History &amp; Tracking</h1>
          <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', marginTop: 4 }}>
            Follow live kitchen updates, inspect bill breakdowns, and safely reorder past meals.
          </p>
        </div>
        <button
          className="btn btn-ghost btn-sm btn-pill"
          disabled={loadingOrders}
          onClick={() => onRefreshOrders()}
        >
          <RefreshCw size={14} className={loadingOrders ? 'spin' : undefined} />
          {loadingOrders ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {/* Filter Pills */}
      {orders.length > 0 && (
        <div className="order-filter-bar" role="tablist" aria-label="Filter orders">
          <button
            role="tab"
            aria-selected={filter === 'all'}
            className={`order-filter-pill ${filter === 'all' ? 'active' : ''}`}
            onClick={() => setFilter('all')}
          >
            All Orders ({orders.length})
          </button>
          <button
            role="tab"
            aria-selected={filter === 'active'}
            className={`order-filter-pill ${filter === 'active' ? 'active' : ''}`}
            onClick={() => setFilter('active')}
          >
            Active ({activeOrdersCount})
          </button>
          <button
            role="tab"
            aria-selected={filter === 'past'}
            className={`order-filter-pill ${filter === 'past' ? 'active' : ''}`}
            onClick={() => setFilter('past')}
          >
            Past ({pastOrdersCount})
          </button>
        </div>
      )}

      {/* Error State */}
      {ordersError && (
        <div className="order-error-banner" role="alert">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <AlertTriangle size={18} />
            <span>{ordersError}</span>
          </div>
          <button
            className="btn btn-ghost btn-sm btn-pill"
            disabled={loadingOrders}
            onClick={() => onRefreshOrders()}
          >
            <RefreshCw size={13} /> Retry
          </button>
        </div>
      )}

      {/* Initial Loading Skeleton */}
      {loadingOrders && orders.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }} aria-busy="true">
          {[1, 2].map((i) => (
            <div key={i} className="card order-skeleton-card">
              <div className="skeleton" style={{ height: 22, width: '38%', borderRadius: 8 }} />
              <div className="skeleton" style={{ height: 14, width: '52%', borderRadius: 6 }} />
              <div className="skeleton" style={{ height: 54, width: '100%', borderRadius: 12 }} />
              <div style={{ display: 'flex', gap: 10 }}>
                <div className="skeleton" style={{ height: 34, width: 140, borderRadius: 999 }} />
                <div className="skeleton" style={{ height: 34, width: 120, borderRadius: 999 }} />
              </div>
            </div>
          ))}
        </div>
      ) : orders.length === 0 && !ordersError ? (
        <div className="card" style={{ padding: 40, textAlign: 'center' }}>
          <div style={{ fontSize: '2.2rem', marginBottom: 8 }}>🛵</div>
          <h3 style={{ fontSize: '1.08rem', marginBottom: 6 }}>No orders placed yet</h3>
          <p style={{ fontSize: '0.86rem', color: 'var(--text-secondary)', marginBottom: 16 }}>
            Add dishes from any open kitchen or ask Twiggy Genie to build your meal.
          </p>
          <button className="btn btn-primary btn-sm btn-pill" onClick={onBrowseRestaurants}>
            Browse Kitchens
          </button>
        </div>
      ) : visibleOrders.length === 0 ? (
        <div className="card" style={{ padding: 32, textAlign: 'center' }}>
          <h3 style={{ fontSize: '1rem', marginBottom: 4 }}>
            No {filter === 'active' ? 'active' : 'past'} orders
          </h3>
          <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
            Switch back to All Orders to view your complete history.
          </p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {visibleOrders.map((order) => {
            const detail = detailCache[order.id] || order
            const currentIdx = STEPS.findIndex((s) => s.key === order.status)
            const cancelDisabledReason = getCancelDisabledReason(order.status)
            const canCancel = cancelDisabledReason === null
            const nextStatus = NEXT_STATUS[order.status]
            const restName = getRestaurantName(detail)
            const restMeta = restaurantMap.get(order.restaurant_id)
            const isRestaurantOpen = restMeta ? restMeta.is_open : true
            const isExpanded = expandedId === order.id
            const isDetailLoading = detailLoadingId === order.id
            const currentDetailError = detailError[order.id]

            return (
              <div
                key={order.id}
                className="card"
                style={{
                  padding: 20,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 14,
                  borderRadius: 'var(--radius-lg)',
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    flexWrap: 'wrap',
                    gap: 10,
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <h3 style={{ fontSize: '1.06rem', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <Store size={16} color="var(--accent-strong)" />
                        {restName}
                      </h3>
                      <span className={`pill ${statusPillClass(order.status)}`}>
                        {order.status.replace(/_/g, ' ').toUpperCase()}
                      </span>
                      {restMeta && !restMeta.is_open && (
                        <span className="pill pill-neutral">Kitchen Closed</span>
                      )}
                    </div>
                    <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: 4 }}>
                      Order #{order.id.slice(0, 8)} · {new Date(order.created_at).toLocaleString()}
                    </p>
                  </div>

                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.22rem', fontWeight: 800 }}>
                      {formatINR(order.total_amount)}
                    </div>
                    <div
                      style={{
                        fontSize: '0.78rem',
                        color: 'var(--text-secondary)',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 4,
                        justifyContent: 'flex-end',
                      }}
                    >
                      <Clock size={12} /> ETA ~{order.estimated_delivery_minutes} mins
                    </div>
                  </div>
                </div>

                {order.status !== 'cancelled' ? (
                  <div className="timeline-bar">
                    {STEPS.map((step, idx) => {
                      const Icon = step.icon
                      const isDone = idx < currentIdx || order.status === 'delivered'
                      const isCurrent = idx === currentIdx && order.status !== 'delivered'
                      return (
                        <div
                          key={step.key}
                          className={`timeline-step ${isDone ? 'done' : ''} ${isCurrent ? 'current' : ''}`}
                        >
                          <div className="timeline-node">
                            <Icon size={15} />
                          </div>
                          <span className="timeline-label">{step.label}</span>
                        </div>
                      )
                    })}
                  </div>
                ) : (
                  <div
                    style={{
                      padding: '10px 14px',
                      borderRadius: 10,
                      background: 'var(--danger-soft)',
                      color: 'var(--danger)',
                      fontSize: '0.84rem',
                      fontWeight: 600,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                    }}
                  >
                    <XCircle size={16} /> This order was cancelled.
                  </div>
                )}

                <div
                  style={{
                    background: 'var(--bg)',
                    border: '1px solid var(--border)',
                    borderRadius: 12,
                    padding: '12px 14px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}
                >
                  {order.items.map((item) => (
                    <div
                      key={item.id}
                      style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem' }}
                    >
                      <span>
                        {item.quantity} × {item.dish_name}
                      </span>
                      <strong>{formatINR(item.line_total)}</strong>
                    </div>
                  ))}
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: '0.78rem',
                      color: 'var(--text-secondary)',
                      paddingTop: 6,
                      borderTop: '1px dashed var(--border-strong)',
                    }}
                  >
                    <MapPin size={13} color="var(--accent-strong)" />{' '}
                    {order.delivery_address || order.delivery_city}
                  </div>
                </div>

                {/* Actions */}
                <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
                  <button
                    className="btn btn-subtle btn-sm btn-pill"
                    disabled={busyId === order.id || !isRestaurantOpen}
                    title={
                      isRestaurantOpen
                        ? `Revalidate dishes and add from ${restName} to cart`
                        : `${restName} is currently closed and cannot accept reorders`
                    }
                    onClick={() => executeReorder(order, false)}
                  >
                    <RotateCcw size={14} className={busyId === order.id ? 'spin' : undefined} />
                    {isRestaurantOpen ? 'Reorder to Cart' : 'Kitchen Closed'}
                  </button>

                  <button
                    className="btn btn-ghost btn-sm btn-pill"
                    aria-expanded={isExpanded}
                    onClick={() => handleToggleDetails(order.id)}
                  >
                    <ReceiptText size={14} />
                    {isExpanded ? 'Hide Details' : 'View Details'}
                    {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  </button>

                  {nextStatus && (
                    <button
                      className="btn btn-primary btn-sm btn-pill"
                      disabled={busyId === order.id}
                      onClick={() => handleAdvance(order)}
                    >
                      <FastForward size={14} /> Advance to {nextStatus.replace(/_/g, ' ')}
                    </button>
                  )}

                  {canCancel ? (
                    <button
                      className="btn btn-danger-soft btn-sm btn-pill"
                      disabled={busyId === order.id}
                      onClick={() => openCancelDialog(order)}
                    >
                      <XCircle size={14} /> Cancel Order
                    </button>
                  ) : (
                    <button
                      className="btn btn-ghost btn-sm btn-pill"
                      disabled
                      title={cancelDisabledReason || 'Order cannot be cancelled'}
                    >
                      <XCircle size={14} /> {order.status === 'cancelled' ? 'Cancelled' : 'Cannot Cancel'}
                    </button>
                  )}
                </div>

                {/* Reorder Outcome Notice */}
                {reorderNotice && reorderNotice.orderId === order.id && (
                  <div className="cart-warning-box" style={{ flexDirection: 'column', gap: 6 }}>
                    <div style={{ fontWeight: 700 }}>
                      Reorder from {reorderNotice.restaurantName}:{' '}
                      {reorderNotice.addedCount > 0
                        ? `${reorderNotice.addedCount} item(s) added using current menu prices.`
                        : 'No items could be added right now.'}
                    </div>
                    {reorderNotice.skipped.map((s, i) => (
                      <div key={`sk-${i}`}>
                        <strong>Skipped {s.dish_name}:</strong> {s.reason}
                      </div>
                    ))}
                    {reorderNotice.priceChanges.map((pc, i) => (
                      <div key={`pc-${i}`}>
                        <strong>Price updated for {pc.dish_name}:</strong>{' '}
                        {formatINR(pc.previous_price)} → {formatINR(pc.current_price)}
                      </div>
                    ))}
                    {reorderNotice.warnings.map((w, i) => (
                      <div key={`wn-${i}`} style={{ fontSize: '0.78rem', opacity: 0.92 }}>
                        {w}
                      </div>
                    ))}
                  </div>
                )}

                {/* Expandable Full Order Detail Panel */}
                {isExpanded && (
                  <div className="order-detail-panel">
                    {isDetailLoading && !detailCache[order.id] ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
                        <RefreshCw size={14} className="spin" /> Loading fresh order details...
                      </div>
                    ) : null}

                    {currentDetailError && (
                      <div className="order-error-banner" role="alert">
                        <span>{currentDetailError}</span>
                        <button
                          className="btn btn-ghost btn-sm btn-pill"
                          onClick={() => loadOrderDetails(order.id)}
                        >
                          Retry
                        </button>
                      </div>
                    )}

                    <div className="order-detail-grid">
                      <div className="order-detail-section">
                        <h4>Order Metadata</h4>
                        <dl className="order-meta-list">
                          <div>
                            <dt>Order ID</dt>
                            <dd style={{ fontFamily: 'monospace', fontSize: '0.78rem', wordBreak: 'break-all' }}>
                              {detail.id}
                            </dd>
                          </div>
                          <div>
                            <dt>Restaurant</dt>
                            <dd>
                              {restName} ({detail.restaurant_id})
                            </dd>
                          </div>
                          <div>
                            <dt>Delivery Address</dt>
                            <dd>{detail.delivery_address || detail.delivery_city}</dd>
                          </div>
                          <div>
                            <dt>Placed On</dt>
                            <dd>{new Date(detail.created_at).toLocaleString()}</dd>
                          </div>
                          {detail.notes && (
                            <div>
                              <dt>Order Notes</dt>
                              <dd>{detail.notes}</dd>
                            </div>
                          )}
                        </dl>
                      </div>

                      <div className="order-detail-section">
                        <h4>Itemized Bill Breakdown</h4>
                        <div className="order-bill-rows">
                          {detail.items.map((item) => (
                            <div key={item.id} className="order-bill-item">
                              <span>
                                {item.quantity} × {item.dish_name}{' '}
                                <small style={{ color: 'var(--text-secondary)' }}>
                                  ({formatINR(item.unit_price)} each)
                                </small>
                              </span>
                              <span>{formatINR(item.line_total)}</span>
                            </div>
                          ))}
                          <div className="order-bill-divider" />
                          <div className="order-bill-row">
                            <span>Subtotal</span>
                            <span>{formatINR(detail.subtotal)}</span>
                          </div>
                          <div className="order-bill-row">
                            <span>GST (5%)</span>
                            <span>{formatINR(detail.tax_amount)}</span>
                          </div>
                          <div className="order-bill-row">
                            <span>Delivery Fee</span>
                            <span>{detail.delivery_fee === 0 ? 'FREE' : formatINR(detail.delivery_fee)}</span>
                          </div>
                          {detail.discount_amount > 0 && (
                            <div className="order-bill-row" style={{ color: 'var(--success)' }}>
                              <span>
                                Discount {detail.promo_code ? `(${detail.promo_code})` : ''}
                              </span>
                              <span>-{formatINR(detail.discount_amount)}</span>
                            </div>
                          )}
                          <div className="order-bill-divider" />
                          <div className="order-bill-row total">
                            <span>Total Paid</span>
                            <span>{formatINR(detail.total_amount)}</span>
                          </div>
                        </div>
                      </div>
                    </div>

                    {detail.status_history && detail.status_history.length > 0 && (
                      <div className="order-detail-section">
                        <h4>Status History</h4>
                        <div className="order-history-log">
                          {detail.status_history.map((entry) => (
                            <div key={entry.id} className="order-history-entry">
                              <span className="order-history-dot" />
                              <div style={{ flex: 1 }}>
                                <div style={{ fontSize: '0.83rem', fontWeight: 700, textTransform: 'capitalize' }}>
                                  {entry.from_status
                                    ? `${entry.from_status.replace(/_/g, ' ')} → ${entry.to_status.replace(/_/g, ' ')}`
                                    : entry.to_status.replace(/_/g, ' ')}
                                </div>
                                {entry.note && (
                                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                                    {entry.note}
                                  </div>
                                )}
                              </div>
                              <time style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                                {new Date(entry.changed_at).toLocaleString()}
                              </time>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    <div
                      className="order-detail-section"
                      style={{
                        flexDirection: 'row',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        flexWrap: 'wrap',
                        gap: 10,
                      }}
                    >
                      <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                        {canCancel
                          ? 'Eligible for cancellation before kitchen preparation begins.'
                          : cancelDisabledReason}
                      </div>
                      {canCancel ? (
                        <button
                          className="btn btn-danger-soft btn-sm btn-pill"
                          disabled={busyId === order.id}
                          onClick={() => openCancelDialog(order)}
                        >
                          <XCircle size={14} /> Cancel Order
                        </button>
                      ) : (
                        <button
                          className="btn btn-ghost btn-sm btn-pill"
                          disabled
                          title={cancelDisabledReason || 'Order cannot be cancelled'}
                        >
                          <XCircle size={14} /> {order.status === 'cancelled' ? 'Cancelled' : 'Cannot Cancel'}
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {/* Cancel Order Confirmation Modal */}
      {cancelTarget && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="cancel-order-title"
        >
          <div className="modal-card" style={{ maxWidth: 450 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: 12,
                    background: 'var(--danger-soft)',
                    color: 'var(--danger)',
                    display: 'grid',
                    placeItems: 'center',
                    flexShrink: 0,
                  }}
                >
                  <XCircle size={20} />
                </div>
                <div>
                  <h2 id="cancel-order-title" style={{ fontSize: '1.14rem' }}>
                    Cancel this order?
                  </h2>
                  <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: 2 }}>
                    Order #{cancelTarget.id.slice(0, 8)} · {getRestaurantName(cancelTarget)}
                  </p>
                </div>
              </div>
              <button
                className="icon-btn"
                onClick={() => {
                  setCancelTarget(null)
                  setCancelNote('')
                }}
                disabled={busyId === cancelTarget.id}
                aria-label="Close cancel order dialog"
              >
                <X size={16} />
              </button>
            </div>

            <p style={{ fontSize: '0.9rem', color: 'var(--text)', lineHeight: 1.55 }}>
              Are you sure you want to cancel your order of{' '}
              <strong>{formatINR(cancelTarget.total_amount)}</strong> from{' '}
              <strong>{getRestaurantName(cancelTarget)}</strong>? This action cannot be undone.
            </p>

            <div>
              <label
                htmlFor="cancel-order-note"
                style={{
                  display: 'block',
                  fontSize: '0.78rem',
                  fontWeight: 700,
                  color: 'var(--text-secondary)',
                  marginBottom: 6,
                }}
              >
                Reason (optional)
              </label>
              <input
                id="cancel-order-note"
                className="input"
                type="text"
                maxLength={500}
                placeholder="e.g., Ordered by mistake"
                value={cancelNote}
                disabled={busyId === cancelTarget.id}
                onChange={(e) => setCancelNote(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-ghost btn-pill"
                onClick={() => {
                  setCancelTarget(null)
                  setCancelNote('')
                }}
                disabled={busyId === cancelTarget.id}
              >
                Keep Order
              </button>
              <button
                type="button"
                className="btn btn-danger-soft btn-pill"
                onClick={handleConfirmCancel}
                disabled={busyId === cancelTarget.id}
              >
                <XCircle size={15} className={busyId === cancelTarget.id ? 'spin' : undefined} />
                {busyId === cancelTarget.id ? 'Cancelling...' : 'Confirm Cancellation'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reorder Cart-Conflict Confirmation Modal */}
      {conflictOrder && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="reorder-conflict-title"
        >
          <div className="modal-card" style={{ maxWidth: 450 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: 12,
                    background: 'var(--warning-soft)',
                    color: 'var(--warning)',
                    display: 'grid',
                    placeItems: 'center',
                    flexShrink: 0,
                  }}
                >
                  <AlertTriangle size={20} />
                </div>
                <div>
                  <h2 id="reorder-conflict-title" style={{ fontSize: '1.14rem' }}>
                    Replace cart to reorder?
                  </h2>
                  <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: 2 }}>
                    Orders can only contain items from one restaurant
                  </p>
                </div>
              </div>
              <button
                className="icon-btn"
                onClick={() => setConflictOrder(null)}
                disabled={busyId === conflictOrder.id}
                aria-label="Close reorder confirmation dialog"
              >
                <X size={16} />
              </button>
            </div>

            <p style={{ fontSize: '0.9rem', color: 'var(--text)', lineHeight: 1.55 }}>
              Your cart currently has items from <strong>{currentCartRestName}</strong>. Clear your
              cart and reorder eligible items from{' '}
              <strong>{getRestaurantName(conflictOrder)}</strong> using current menu prices?
            </p>

            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-ghost btn-pill"
                onClick={() => setConflictOrder(null)}
                disabled={busyId === conflictOrder.id}
              >
                Keep Cart
              </button>
              <button
                type="button"
                className="btn btn-primary btn-pill"
                onClick={() => executeReorder(conflictOrder, true)}
                disabled={busyId === conflictOrder.id}
              >
                <RotateCcw size={15} className={busyId === conflictOrder.id ? 'spin' : undefined} />
                {busyId === conflictOrder.id ? 'Reordering...' : 'Clear & Reorder'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
