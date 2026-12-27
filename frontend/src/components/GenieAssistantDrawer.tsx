import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  CheckCircle2,
  Loader2,
  Maximize2,
  Send,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react'
import { streamChat } from '../api/client'
import {
  ChatRecommendationCards,
  extractCardsFromToolCalls,
  type ChatRecCard,
} from './ChatRecommendationCards'
import { ChatMessageContent } from './ChatMessageContent'
import type { Cart, ConversationMessage, UserProfile } from '../types/api'

interface GenieAssistantDrawerProps {
  token: string
  profile: UserProfile | null
  open: boolean
  onOpenChange: (open: boolean) => void
  onExpandFullChat: () => void
  onSyncCommerceState: () => void
  onCartUpdated: (cart: Cart) => void
  onViewMenu: (restaurantId: string) => void
  onCompare: (dishQuery: string) => void
  notify: (msg: string, type?: 'success' | 'error') => void
}

interface LocalToolEvent {
  tool: string
  is_error?: boolean
  done?: boolean
}

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: 'Searching restaurants',
  get_menu: 'Reading menu',
  add_to_cart: 'Adding to cart',
  view_cart: 'Checking cart',
  preview_order: 'Previewing order',
  place_order: 'Placing order',
  track_order: 'Tracking order',
  cancel_order: 'Cancelling order',
}

export function GenieAssistantDrawer({
  token,
  profile,
  open,
  onOpenChange,
  onExpandFullChat,
  onSyncCommerceState,
  onCartUpdated,
  onViewMenu,
  onCompare,
  notify,
}: GenieAssistantDrawerProps) {
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [cardsByMsgId, setCardsByMsgId] = useState<Record<string, ChatRecCard[]>>({})
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [liveTools, setLiveTools] = useState<LocalToolEvent[]>([])
  const endRef = useRef<HTMLDivElement | null>(null)

  const city = profile?.city || 'Bengaluru'
  const quickChips = [
    `Find ${profile?.diet || 'veg'} food in ${city}`,
    `Meals under ₹${profile?.default_budget || 500}`,
    'Preview my order',
    'Track my order',
  ]

  useEffect(() => {
    if (open) {
      endRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [open, messages, streamingText, liveTools])

  const sendMessage = async (textToSend: string) => {
    const trimmed = textToSend.trim()
    if (!trimmed || streaming) return

    setMessages((prev) => [
      ...prev,
      {
        id: `drawer-user-${Date.now()}`,
        role: 'user',
        content: trimmed,
        created_at: new Date().toISOString(),
      },
    ])
    setInput('')
    setStreaming(true)
    setStreamingText('')
    setLiveTools([])

    let accumulated = ''
    let shouldSyncCommerce = false
    const completedTools: ConversationMessage['tool_calls'] = []

    try {
      await streamChat(
        token,
        { message: trimmed, conversation_id: conversationId },
        (ev) => {
          if (ev.event === 'conversation' && typeof ev.data.conversation_id === 'string') {
            setConversationId(ev.data.conversation_id)
          } else if (ev.event === 'tool_call' && typeof ev.data.tool === 'string') {
            const toolName = ev.data.tool
            setLiveTools((prev) => [...prev, { tool: toolName, done: false }])
            if (['add_to_cart', 'place_order', 'cancel_order'].includes(toolName)) {
              shouldSyncCommerce = true
            }
          } else if (ev.event === 'tool_result' && typeof ev.data.tool === 'string') {
            const toolName = ev.data.tool
            const isError = Boolean(ev.data.is_error)
            completedTools.push({
              tool: toolName,
              is_error: isError,
              result: ev.data.result,
            })
            setLiveTools((prev) => {
              const next = [...prev]
              for (let i = next.length - 1; i >= 0; i--) {
                if (next[i].tool === toolName && !next[i].done) {
                  next[i] = { tool: toolName, is_error: isError, done: true }
                  break
                }
              }
              return next
            })
          } else if (ev.event === 'delta' && typeof ev.data.text === 'string') {
            accumulated += ev.data.text
            setStreamingText(accumulated)
          } else if (ev.event === 'done') {
            const finalText =
              typeof ev.data.response === 'string' ? ev.data.response : accumulated
            const msgId = `drawer-ai-${Date.now()}`
            const streamedCards = Array.isArray(ev.data.recommendations)
              ? (ev.data.recommendations as ChatRecCard[])
              : []
            setMessages((prev) => [
              ...prev,
              {
                id: msgId,
                role: 'assistant',
                content: finalText,
                tool_calls: completedTools.length ? completedTools : null,
                created_at: new Date().toISOString(),
              },
            ])
            if (streamedCards.length) {
              setCardsByMsgId((prev) => ({ ...prev, [msgId]: streamedCards }))
            }
            setStreamingText('')
            setLiveTools([])
          } else if (ev.event === 'error') {
            const errMsg =
              typeof ev.data.message === 'string'
                ? ev.data.message
                : 'Genie encountered an error.'
            notify(errMsg, 'error')
            setMessages((prev) => [
              ...prev,
              {
                id: `drawer-err-${Date.now()}`,
                role: 'assistant',
                content: `⚠️ ${errMsg}`,
                created_at: new Date().toISOString(),
              },
            ])
            setStreamingText('')
            setLiveTools([])
          }
        },
      )
      if (shouldSyncCommerce) {
        onSyncCommerceState()
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Streaming failed', 'error')
      setStreamingText('')
      setLiveTools([])
    } finally {
      setStreaming(false)
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    sendMessage(input)
  }

  if (!open) {
    return (
      <button
        className="ai-fab"
        onClick={() => onOpenChange(true)}
        aria-label="Open Twiggy Genie AI Assistant"
      >
        <Sparkles size={17} /> Ask Genie AI
      </button>
    )
  }

  return (
    <section className="ai-drawer" aria-label="Twiggy Genie AI Assistant">
      <div className="ai-drawer-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: 9, minWidth: 0 }}>
          <div className="hero-ai-icon" style={{ width: 34, height: 34, borderRadius: 10 }}>
            <Sparkles size={17} />
          </div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: '0.95rem' }}>
              Twiggy Genie AI
            </div>
            <div style={{ fontSize: '0.72rem', color: 'var(--accent-ink)' }}>
              Live MCP · {profile?.diet?.toUpperCase() || 'VEG'} guardrails active
            </div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 4 }}>
          <button
            className="icon-btn"
            style={{ width: 30, height: 30 }}
            onClick={() => {
              onOpenChange(false)
              onExpandFullChat()
            }}
            title="Open full chat view"
            aria-label="Expand chat"
          >
            <Maximize2 size={14} />
          </button>
          <button
            className="icon-btn"
            style={{ width: 30, height: 30 }}
            onClick={() => onOpenChange(false)}
            aria-label="Close AI assistant"
          >
            <X size={15} />
          </button>
        </div>
      </div>

      <div className="chat-messages">
        {messages.length === 0 && !streaming && (
          <div style={{ margin: 'auto', textAlign: 'center', padding: '18px 10px' }}>
            <div style={{ fontSize: '1.8rem', marginBottom: 6 }}>✨</div>
            <h4 style={{ fontSize: '0.96rem', marginBottom: 5 }}>Need meal ideas?</h4>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Ask me to search restaurants, check allergens, stay under your budget, preview
              totals, or track orders.
            </p>
          </div>
        )}

        {messages.map((m) => {
          const recCards =
            m.role === 'assistant'
              ? cardsByMsgId[m.id] || extractCardsFromToolCalls(m.tool_calls, 3)
              : []
          return (
            <div key={m.id} className={`msg-row ${m.role === 'user' ? 'user' : 'assistant'}`}>
              {m.tool_calls && m.tool_calls.length > 0 && (
                <div className="tool-pills-wrap">
                  {m.tool_calls.map((tc, idx) => (
                    <span
                      key={`${tc.tool}-${idx}`}
                      className={`tool-pill ${tc.is_error ? 'error' : ''}`}
                    >
                      <CheckCircle2 size={11} /> {TOOL_LABELS[tc.tool] || tc.tool}
                    </span>
                  ))}
                </div>
              )}
              <div className={`msg-bubble ${m.role === 'user' ? 'user' : 'assistant'}`}>
                {m.role === 'assistant' ? (
                  <ChatMessageContent text={m.content} />
                ) : (
                  m.content
                )}
              </div>
              {recCards.length > 0 && (
                <ChatRecommendationCards
                  token={token}
                  cards={recCards}
                  compact
                  onViewMenu={(rid) => {
                    onOpenChange(false)
                    onViewMenu(rid)
                  }}
                  onCompare={(q) => {
                    onOpenChange(false)
                    onCompare(q)
                  }}
                  onCartUpdated={onCartUpdated}
                  notify={notify}
                />
              )}
            </div>
          )
        })}

        {streaming && (
          <div className="msg-row assistant">
            {liveTools.length > 0 && (
              <div className="tool-pills-wrap">
                {liveTools.map((t, idx) => (
                  <span
                    key={`${t.tool}-${idx}`}
                    className={`tool-pill ${t.is_error ? 'error' : ''}`}
                  >
                    {t.done ? <CheckCircle2 size={11} /> : <Loader2 size={11} className="spin" />}
                    <Wrench size={10} /> {TOOL_LABELS[t.tool] || t.tool}
                  </span>
                ))}
              </div>
            )}
            {streamingText ? (
              <div className="msg-bubble assistant">
                <ChatMessageContent text={streamingText} />
              </div>
            ) : (
              <div className="typing-dots">
                <span />
                <span />
                <span />
              </div>
            )}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="prompt-chips">
        {quickChips.map((chip) => (
          <button
            key={chip}
            type="button"
            className="prompt-chip"
            disabled={streaming}
            onClick={() => sendMessage(chip)}
          >
            {chip}
          </button>
        ))}
      </div>

      <form className="chat-composer" onSubmit={handleSubmit}>
        <input
          className="input"
          style={{ padding: '9px 12px', fontSize: '0.85rem' }}
          placeholder="Ask Genie anything..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
        />
        <button
          className="btn btn-primary btn-sm"
          type="submit"
          disabled={streaming || !input.trim()}
          aria-label="Send message"
        >
          <Send size={14} />
        </button>
      </form>
    </section>
  )
}
