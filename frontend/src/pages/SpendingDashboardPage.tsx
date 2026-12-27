import { useEffect, useState } from 'react'
import {
  BarChart3,
  Calendar,
  Info,
  Receipt,
  RefreshCw,
  TrendingUp,
  Trophy,
  Wallet,
} from 'lucide-react'
import { api } from '../api/client'
import type { SpendingDashboardResponse } from '../types/api'
import { formatINR } from '../utils/cuisineVisuals'

interface SpendingDashboardPageProps {
  token: string
  onBrowseRestaurants: () => void
}

function SimpleBarChart({
  data,
  valueKey,
  labelKey,
  color = 'var(--green)',
  formatValue = (v: number) => formatINR(v),
}: {
  data: Record<string, string | number>[]
  valueKey: string
  labelKey: string
  color?: string
  formatValue?: (v: number) => string
}) {
  const maxVal = Math.max(1, ...data.map((d) => Number(d[valueKey] || 0)))
  return (
    <div className="svg-bar-chart">
      {data.map((d, idx) => {
        const val = Number(d[valueKey] || 0)
        const pct = Math.max(val > 0 ? 6 : 2, (val / maxVal) * 100)
        const rawLabel = String(d[labelKey] || '')
        const shortLabel = rawLabel.length === 10 ? rawLabel.slice(5) : rawLabel
        return (
          <div key={`${rawLabel}-${idx}`} className="chart-col" title={`${rawLabel}: ${formatValue(val)}`}>
            <div className="chart-val">{val > 0 ? formatValue(val) : '0'}</div>
            <div className="chart-track">
              <div
                className="chart-fill"
                style={{ height: `${pct}%`, background: val > 0 ? color : 'var(--border-strong)' }}
              />
            </div>
            <div className="chart-lbl">{shortLabel}</div>
          </div>
        )
      })}
    </div>
  )
}

export function SpendingDashboardPage({
  token,
  onBrowseRestaurants,
}: SpendingDashboardPageProps) {
  const [data, setData] = useState<SpendingDashboardResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.getSpendingDashboard(token)
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load spending analytics.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [token])

  if (loading) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <div className="skeleton" style={{ height: 42, width: '40%' }} />
        <div className="stats-strip">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="skeleton" style={{ height: 84 }} />
          ))}
        </div>
        <div className="skeleton" style={{ height: 220 }} />
      </div>
    )
  }

  if (error) {
    return (
      <div className="card" style={{ padding: 24, borderColor: 'var(--danger)', color: 'var(--danger)' }}>
        {error}
      </div>
    )
  }

  if (!data || !data.has_orders) {
    return (
      <div className="card" style={{ padding: 48, textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12 }}>
        <div
          style={{
            width: 64,
            height: 64,
            borderRadius: '50%',
            background: 'var(--accent-soft)',
            display: 'grid',
            placeItems: 'center',
            color: 'var(--accent-ink)',
          }}
        >
          <BarChart3 size={30} />
        </div>
        <h2 style={{ fontSize: '1.25rem' }}>No Spending Data Yet</h2>
        <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', maxWidth: 420 }}>
          Once you place an order, you’ll see your real weekly and monthly spending charts,
          average order value, favorite kitchens, and budget utilization here.
        </p>
        {data && data.summary.cancelled_orders_count > 0 && (
          <span className="pill pill-neutral">
            {data.summary.cancelled_orders_count} cancelled order(s) excluded from spending totals
          </span>
        )}
        <button className="btn btn-primary btn-pill" onClick={onBrowseRestaurants}>
          Browse Restaurants
        </button>
      </div>
    )
  }

  const { summary, budget, charts, spending_by_restaurant, most_frequent_dishes } = data
  const utilPct = Math.min(100, Math.max(0, budget.average_order_utilization_pct))

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
      <div className="section-head">
        <div>
          <h1 style={{ fontSize: '1.5rem', display: 'flex', alignItems: 'center', gap: 8 }}>
            <BarChart3 size={22} color="var(--green)" /> Food Spending Dashboard
          </h1>
          <p className="section-sub">
            Your personal order analytics in {data.timezone} · Cancelled orders excluded
          </p>
        </div>
        <button className="btn btn-ghost btn-sm btn-pill" onClick={load}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {/* KPI Strip */}
      <div className="stats-strip">
        <div className="stat-tile">
          <div className="stat-tile-icon" style={{ background: 'var(--green-soft)', color: 'var(--green)' }}>
            <Calendar size={18} />
          </div>
          <div>
            <div className="stat-tile-value">{formatINR(summary.spending_this_week)}</div>
            <div className="stat-tile-label">This week ({summary.orders_this_week} orders)</div>
          </div>
        </div>

        <div className="stat-tile">
          <div className="stat-tile-icon" style={{ background: 'var(--accent-soft)', color: 'var(--accent-ink)' }}>
            <TrendingUp size={18} />
          </div>
          <div>
            <div className="stat-tile-value">{formatINR(summary.spending_this_month)}</div>
            <div className="stat-tile-label">Last 30 days ({summary.orders_this_month} orders)</div>
          </div>
        </div>

        <div className="stat-tile">
          <div className="stat-tile-icon" style={{ background: 'var(--bg-warm)', color: 'var(--text)' }}>
            <Receipt size={18} />
          </div>
          <div>
            <div className="stat-tile-value">{formatINR(summary.average_order_value)}</div>
            <div className="stat-tile-label">Avg order ({summary.total_orders} total)</div>
          </div>
        </div>

        <div className="stat-tile">
          <div className="stat-tile-icon" style={{ background: 'var(--accent-soft)', color: 'var(--accent-strong)' }}>
            <Trophy size={18} />
          </div>
          <div>
            <div className="stat-tile-value">
              {summary.highest_order ? formatINR(summary.highest_order.total_amount) : '₹0'}
            </div>
            <div className="stat-tile-label">Highest order</div>
          </div>
        </div>
      </div>

      {/* Budget Utilization Card */}
      <div className="card" style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Wallet size={18} color="var(--accent-strong)" />
            <h3 style={{ fontSize: '1rem' }}>Budget Utilization</h3>
          </div>
          <span className={`pill ${budget.average_order_utilization_pct > 100 ? 'pill-danger' : 'pill-green'}`}>
            {budget.average_order_utilization_pct}% of {formatINR(budget.per_order_budget)} per-order budget
          </span>
        </div>
        <div className="progress-track">
          <div
            className="progress-fill"
            style={{
              width: `${utilPct}%`,
              background:
                budget.average_order_utilization_pct > 100 ? 'var(--danger)' : 'var(--green)',
            }}
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', color: 'var(--text-secondary)', flexWrap: 'wrap', gap: 8 }}>
          <span>
            Orders over budget: <strong>{budget.orders_over_budget}</strong>
          </span>
          <span>
            30-day reference ({formatINR(budget.monthly_reference_budget)}):{' '}
            <strong>{budget.monthly_utilization_pct}% used</strong>
          </span>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="analytics-grid">
        <div className="card" style={{ padding: 18 }}>
          <h3 style={{ fontSize: '1rem', marginBottom: 4 }}>Weekly Spending (Last 7 Days)</h3>
          <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: 14 }}>
            Daily INR spend excluding cancelled orders
          </p>
          <SimpleBarChart
            data={charts.weekly_spending}
            valueKey="amount"
            labelKey="date"
            color="var(--green)"
          />
        </div>

        <div className="card" style={{ padding: 18 }}>
          <h3 style={{ fontSize: '1rem', marginBottom: 4 }}>Monthly Spending (4 Weeks)</h3>
          <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: 14 }}>
            Rolling weekly buckets across the last 30 days
          </p>
          <SimpleBarChart
            data={charts.monthly_spending}
            valueKey="amount"
            labelKey="label"
            color="var(--accent-strong)"
          />
        </div>

        <div className="card" style={{ padding: 18 }}>
          <h3 style={{ fontSize: '1rem', marginBottom: 4 }}>Order Frequency (Last 7 Days)</h3>
          <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: 14 }}>
            Number of non-cancelled orders per day
          </p>
          <SimpleBarChart
            data={charts.order_frequency}
            valueKey="orders"
            labelKey="date"
            color="#2B7A78"
            formatValue={(v) => String(v)}
          />
        </div>

        <div className="card" style={{ padding: 18 }}>
          <h3 style={{ fontSize: '1rem', marginBottom: 4 }}>Spending by Restaurant</h3>
          <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: 14 }}>
            {summary.most_frequent_restaurant
              ? `Most ordered: ${summary.most_frequent_restaurant.restaurant_name} (${summary.most_frequent_restaurant.order_count}×)`
              : 'Kitchen-wise totals'}
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {spending_by_restaurant.slice(0, 6).map((r) => {
              const maxR = Math.max(1, spending_by_restaurant[0]?.total_spent || 1)
              return (
                <div key={r.restaurant_id} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem' }}>
                    <span style={{ fontWeight: 700 }}>{r.restaurant_name}</span>
                    <span>
                      <strong>{formatINR(r.total_spent)}</strong> · {r.order_count} order
                      {r.order_count > 1 ? 's' : ''}
                    </span>
                  </div>
                  <div className="progress-track" style={{ height: 8 }}>
                    <div
                      className="progress-fill"
                      style={{
                        width: `${Math.max(4, (r.total_spent / maxR) * 100)}%`,
                        background: 'var(--accent)',
                      }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* Frequently Ordered Dishes Table */}
      <div className="card" style={{ padding: 18, overflowX: 'auto' }}>
        <h3 style={{ fontSize: '1rem', marginBottom: 10 }}>Most Frequently Ordered Dishes</h3>
        <table className="data-table">
          <thead>
            <tr>
              <th>Dish</th>
              <th>Quantity Ordered</th>
              <th>Total Spent</th>
            </tr>
          </thead>
          <tbody>
            {most_frequent_dishes.map((d) => (
              <tr key={d.dish_id}>
                <td>
                  <strong>{d.dish_name}</strong>
                </td>
                <td>{d.quantity_ordered}</td>
                <td>{formatINR(d.total_spent)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div
        className="card"
        style={{
          padding: '12px 16px',
          display: 'flex',
          gap: 9,
          alignItems: 'flex-start',
          fontSize: '0.78rem',
          color: 'var(--text-secondary)',
        }}
      >
        <Info size={15} style={{ flexShrink: 0, marginTop: 1 }} />
        <span>
          {data.methodology} Status breakdown: <strong>{summary.delivered_orders_count}</strong>{' '}
          delivered, <strong>{summary.pending_orders_count}</strong> pending,{' '}
          <strong>{summary.cancelled_orders_count}</strong> cancelled.
        </span>
      </div>
    </div>
  )
}
