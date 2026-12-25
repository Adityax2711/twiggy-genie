import { useState } from 'react'
import {
  Check,
  ChefHat,
  Clock,
  FastForward,
  MapPin,
  PackageCheck,
  RefreshCw,
  Truck,
  XCircle,
} from 'lucide-react'
import { api } from '../api/client'
import type { Order, OrderStatus } from '../types/api'
import { formatINR } from '../utils/cuisineVisuals'

interface OrdersPageProps {
  token: string
  orders: Order[]
  onRefreshOrders: () => Promise<void>
  notify: (msg: string, type?: 'success' | 'error') => void
}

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
      return 'pill-sage'
    case 'cancelled':
      return 'pill-danger'
    case 'out_for_delivery':
      return 'pill-coral'
    case 'preparing':
      return 'pill-butter'
    default:
      return 'pill-lavender'
  }
}

export function OrdersPage({ token, orders, onRefreshOrders, notify }: OrdersPageProps) {
  const [busyId, setBusyId] = useState<string | null>(null)

  const handleAdvance = async (order: Order) => {
    const next = NEXT_STATUS[order.status]
    if (!next) return
    setBusyId(order.id)
    try {
      await api.updateOrderStatus(token, order.id, next, `Simulated transition to ${next}`)
      await onRefreshOrders()
      notify(`Order moved to ${next.replace(/_/g, ' ')}`)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Status update failed', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleCancel = async (order: Order) => {
    setBusyId(order.id)
    try {
      await api.cancelOrder(token, order.id, 'Cancelled from dashboard')
      await onRefreshOrders()
      notify('Order cancelled')
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not cancel order', 'error')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <div>
          <h1 style={{ fontSize: '1.45rem' }}>Order Tracking</h1>
          <p style={{ fontSize: '0.88rem', color: 'var(--olive-muted)', marginTop: 4 }}>
            Follow live kitchen progress, delivery estimates, and order history.
          </p>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={() => onRefreshOrders()}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {orders.length === 0 ? (
        <div className="card" style={{ padding: 36, textAlign: 'center' }}>
          <div style={{ fontSize: '2rem', marginBottom: 8 }}>🛵</div>
          <h3 style={{ fontSize: '1.05rem', marginBottom: 6 }}>No orders yet</h3>
          <p style={{ fontSize: '0.86rem', color: 'var(--olive-muted)' }}>
            Add items from any open restaurant or ask Genie AI to place your first meal!
          </p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {orders.map((order) => {
            const currentIdx = STEPS.findIndex((s) => s.key === order.status)
            const canCancel = order.status === 'pending' || order.status === 'confirmed'
            const nextStatus = NEXT_STATUS[order.status]

            return (
              <div key={order.id} className="card" style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 10 }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <h3 style={{ fontSize: '1.02rem' }}>Restaurant {order.restaurant_id}</h3>
                      <span className={`pill ${statusPillClass(order.status)}`}>
                        {order.status.replace(/_/g, ' ').toUpperCase()}
                      </span>
                    </div>
                    <p style={{ fontSize: '0.78rem', color: 'var(--olive-muted)', marginTop: 4 }}>
                      Order #{order.id.slice(0, 8)} ·{' '}
                      {new Date(order.created_at).toLocaleString()}
                    </p>
                  </div>

                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.18rem', fontWeight: 800 }}>
                      {formatINR(order.total_amount)}
                    </div>
                    <div style={{ fontSize: '0.78rem', color: 'var(--olive-muted)', display: 'flex', alignItems: 'center', gap: 4, justifyContent: 'flex-end' }}>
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
                    background: 'var(--ivory)',
                    border: '1px solid var(--border)',
                    borderRadius: 12,
                    padding: '10px 14px',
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
                      color: 'var(--olive-muted)',
                      paddingTop: 6,
                      borderTop: '1px dashed var(--border-strong)',
                    }}
                  >
                    <MapPin size={13} /> {order.delivery_address || order.delivery_city}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                  {nextStatus && (
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={busyId === order.id}
                      onClick={() => handleAdvance(order)}
                    >
                      <FastForward size={14} /> Advance to {nextStatus.replace(/_/g, ' ')}
                    </button>
                  )}
                  {canCancel && (
                    <button
                      className="btn btn-danger-soft btn-sm"
                      disabled={busyId === order.id}
                      onClick={() => handleCancel(order)}
                    >
                      <XCircle size={14} /> Cancel Order
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
