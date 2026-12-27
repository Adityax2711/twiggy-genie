import { AlertCircle, CheckCircle2 } from 'lucide-react'

export interface ToastItem {
  id: number
  message: string
  type: 'success' | 'error'
}

export function ToastHost({ toasts }: { toasts: ToastItem[] }) {
  if (!toasts.length) return null
  return (
    <div className="toast-stack" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.type === 'error' ? 'error' : ''}`}>
          {t.type === 'error' ? (
            <AlertCircle size={17} color="var(--danger)" style={{ flexShrink: 0 }} />
          ) : (
            <CheckCircle2 size={17} color="var(--green)" style={{ flexShrink: 0 }} />
          )}
          <span>{t.message}</span>
        </div>
      ))}
    </div>
  )
}
