import { createContext, useContext } from 'react'
import { AlertTriangle, RefreshCw, X } from 'lucide-react'
import { ApiError } from '../api/client'

export interface ReplaceCartPending {
  dishId: string
  dishName: string
  quantity: number
  newRestaurantId?: string
  newRestaurantName?: string
  currentRestaurantId?: string | null
  currentRestaurantName?: string | null
}

export function isDifferentRestaurantError(err: unknown): boolean {
  if (!(err instanceof ApiError)) return false
  return err.status === 409 && /different restaurant|already contains items from restaurant/i.test(err.message)
}

export function extractRestaurantIdFromConflict(message: string): string | null {
  const match = message.match(/restaurant\s+'([^']+)'/i)
  return match ? match[1] : null
}

interface CartConflictContextValue {
  requestReplaceCart: (pending: ReplaceCartPending) => void
}

export const CartConflictContext = createContext<CartConflictContextValue | null>(null)

export function useCartConflict() {
  return useContext(CartConflictContext)
}

interface ReplaceCartModalProps {
  pending: ReplaceCartPending | null
  busy: boolean
  onKeep: () => void
  onConfirmReplace: () => void
}

export function ReplaceCartModal({
  pending,
  busy,
  onKeep,
  onConfirmReplace,
}: ReplaceCartModalProps) {
  if (!pending) return null

  const currentLabel = pending.currentRestaurantName
    ? `${pending.currentRestaurantName}${pending.currentRestaurantId ? ` (${pending.currentRestaurantId})` : ''}`
    : pending.currentRestaurantId || 'another restaurant'

  const nextLabel = pending.newRestaurantName
    ? pending.newRestaurantName
    : pending.newRestaurantId || 'the new restaurant'

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="replace-cart-title"
    >
      <div className="modal-card" style={{ maxWidth: 440 }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            gap: 10,
          }}
        >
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
              <h2 id="replace-cart-title" style={{ fontSize: '1.15rem' }}>
                Replace cart item?
              </h2>
              <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: 2 }}>
                Orders can only contain items from one restaurant
              </p>
            </div>
          </div>
          <button
            className="icon-btn"
            onClick={onKeep}
            disabled={busy}
            aria-label="Close replace cart dialog"
          >
            <X size={16} />
          </button>
        </div>

        <p style={{ fontSize: '0.9rem', color: 'var(--text)', lineHeight: 1.55 }}>
          Your cart has items from <strong>{currentLabel}</strong>. Replace cart with{' '}
          <strong>{pending.dishName}</strong> from <strong>{nextLabel}</strong>?
        </p>

        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn btn-ghost btn-pill"
            onClick={onKeep}
            disabled={busy}
          >
            Keep Cart
          </button>
          <button
            type="button"
            className="btn btn-primary btn-pill"
            onClick={onConfirmReplace}
            disabled={busy}
          >
            <RefreshCw size={15} className={busy ? 'spin' : undefined} />
            {busy ? 'Replacing...' : 'Clear & Add Item'}
          </button>
        </div>
      </div>
    </div>
  )
}
