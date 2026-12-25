import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  CheckCircle2,
  Loader2,
  MessageSquarePlus,
  Send,
  Sparkles,
  Trash2,
  Wrench,
} from 'lucide-react'
import { api, streamChat } from '../api/client'
import type { ConversationMessage, ConversationSummary, UserProfile } from '../types/api'

interface ChatPageProps {
  token: string
  profile: UserProfile | null
  initialPrompt: string | null
  onConsumeInitialPrompt: () => void
  onSyncCommerceState: () => void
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

export function ChatPage({
  token,
  profile,
  initialPrompt,
  onConsumeInitialPrompt,
  onSyncCommerceState,
  notify,
}: ChatPageProps) {
  const [threads, setThreads] = useState<ConversationSummary[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [liveTools, setLiveTools] = useState<LocalToolEvent[]>([])
  const endRef = useRef<HTMLDivElement | null>(null)

  const city = profile?.city || 'Bengaluru'
  const suggestedChips = [
    `Find open ${profile?.diet || 'veg'} restaurants in ${city}`,
    'Show me the menu of R001',
    'Add 1 Mysore Masala Dosa from R001 to my cart',
    'Preview my order total',
    'Track my latest order',
  ]

  const loadThreads = async () => {
    try {
      const res = await api.listConversations(token)
      setThreads(res.items)
    } catch {
      // ignore initial load errors
    }
  }

  useEffect(() => {
    loadThreads()
  }, [token])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingText, liveTools])

  const openThread = async (id: string) => {
    setActiveId(id)
    try {
      const detail = await api.getConversation(token, id)
      setMessages(detail.messages)
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load conversation', 'error')
    }
  }

  const startNewChat = () => {
    setActiveId(null)
    setMessages([])
    setStreamingText('')
    setLiveTools([])
  }

  const removeThread = async (id: string) => {
    try {
      await api.deleteConversation(token, id)
      if (activeId === id) startNewChat()
      await loadThreads()
      notify('Conversation deleted')
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to delete conversation', 'error')
    }
  }

  const sendMessage = async (textToSend: string) => {
    const trimmed = textToSend.trim()
    if (!trimmed || streaming) return

    const optimisticUser: ConversationMessage = {
      id: `local-user-${Date.now()}`,
      role: 'user',
      content: trimmed,
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, optimisticUser])
    setInput('')
    setStreaming(true)
    setStreamingText('')
    setLiveTools([])

    let resolvedConvId = activeId
    let accumulated = ''
    let shouldSyncCommerce = false
    const completedTools: ConversationMessage['tool_calls'] = []

    try {
      await streamChat(
        token,
        { message: trimmed, conversation_id: activeId },
        (ev) => {
          if (ev.event === 'conversation' && typeof ev.data.conversation_id === 'string') {
            resolvedConvId = ev.data.conversation_id
            setActiveId(resolvedConvId)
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
            setMessages((prev) => [
              ...prev,
              {
                id: `local-assistant-${Date.now()}`,
                role: 'assistant',
                content: finalText,
                tool_calls: completedTools.length ? completedTools : null,
                created_at: new Date().toISOString(),
              },
            ])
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
                id: `local-err-${Date.now()}`,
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
      await loadThreads()
      if (shouldSyncCommerce) {
        onSyncCommerceState()
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Streaming failed'
      notify(msg, 'error')
      setStreamingText('')
      setLiveTools([])
    } finally {
      setStreaming(false)
    }
  }

  useEffect(() => {
    if (initialPrompt && !streaming) {
      const p = initialPrompt
      onConsumeInitialPrompt()
      sendMessage(p)
    }
  }, [initialPrompt])

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    sendMessage(input)
  }

  return (
    <div className="chat-layout">
      {/* Conversations List */}
      <div className="card chat-history-panel">
        <button className="btn btn-lavender btn-sm" onClick={startNewChat} disabled={streaming}>
          <MessageSquarePlus size={15} /> New Chat
        </button>

        <div className="chat-history-list">
          {threads.length === 0 ? (
            <p style={{ fontSize: '0.78rem', color: 'var(--olive-subtle)', padding: '8px 4px' }}>
              Your saved conversations will appear here.
            </p>
          ) : (
            threads.map((t) => (
              <div key={t.id} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                <button
                  className={`chat-thread-btn ${activeId === t.id ? 'active' : ''}`}
                  onClick={() => openThread(t.id)}
                  disabled={streaming}
                >
                  <span
                    style={{
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {t.title || 'Untitled chat'}
                  </span>
                </button>
                <button
                  className="btn btn-ghost btn-sm"
                  style={{ padding: 6 }}
                  onClick={() => removeThread(t.id)}
                  aria-label="Delete conversation"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main AI Chat Stream */}
      <div className="card chat-main-panel">
        <div
          style={{
            padding: '14px 18px',
            borderBottom: '1px solid var(--border)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            background: 'var(--white)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 12,
                background: 'var(--lavender-soft)',
                color: 'var(--lavender-deep)',
                display: 'grid',
                placeItems: 'center',
                border: '1px solid var(--lavender)',
              }}
            >
              <Sparkles size={18} />
            </div>
            <div>
              <h2 style={{ fontSize: '1.02rem' }}>Twiggy Genie Assistant</h2>
              <p style={{ fontSize: '0.76rem', color: 'var(--olive-muted)' }}>
                Connected to live MCP tools · Respects your {profile?.diet || 'diet'} preferences &
                allergens
              </p>
            </div>
          </div>
          <span className="pill pill-lavender">Streaming SSE</span>
        </div>

        <div className="chat-messages">
          {messages.length === 0 && !streaming && (
            <div
              style={{
                margin: 'auto',
                textAlign: 'center',
                maxWidth: 440,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 10,
                padding: '24px 10px',
              }}
            >
              <div
                style={{
                  width: 58,
                  height: 58,
                  borderRadius: 18,
                  background: 'var(--lavender-soft)',
                  border: '1px solid var(--lavender)',
                  display: 'grid',
                  placeItems: 'center',
                  color: 'var(--lavender-deep)',
                }}
              >
                <Sparkles size={26} />
              </div>
              <h3 style={{ fontSize: '1.1rem' }}>Hi! I’m Twiggy Genie</h3>
              <p style={{ fontSize: '0.88rem', color: 'var(--olive-muted)' }}>
                Tell me what you feel like eating in English or Hinglish. I’ll search real
                kitchens, filter by your diet & allergens, preview totals, and only place an
                order once you explicitly approve.
              </p>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className={`msg-row ${m.role === 'user' ? 'user' : 'assistant'}`}>
              {m.tool_calls && m.tool_calls.length > 0 && (
                <div className="tool-pills-wrap">
                  {m.tool_calls.map((tc, idx) => (
                    <span
                      key={`${tc.tool}-${idx}`}
                      className={`tool-pill ${tc.is_error ? 'error' : ''}`}
                    >
                      <CheckCircle2 size={12} /> {TOOL_LABELS[tc.tool] || tc.tool}
                    </span>
                  ))}
                </div>
              )}
              <div className={`msg-bubble ${m.role === 'user' ? 'user' : 'assistant'}`}>
                {m.content}
              </div>
            </div>
          ))}

          {streaming && (
            <div className="msg-row assistant">
              {liveTools.length > 0 && (
                <div className="tool-pills-wrap">
                  {liveTools.map((t, idx) => (
                    <span
                      key={`${t.tool}-${idx}`}
                      className={`tool-pill ${t.is_error ? 'error' : ''}`}
                    >
                      {t.done ? (
                        <CheckCircle2 size={12} />
                      ) : (
                        <Loader2 size={12} className="spin" />
                      )}
                      <Wrench size={11} /> {TOOL_LABELS[t.tool] || t.tool}
                    </span>
                  ))}
                </div>
              )}
              {streamingText ? (
                <div className="msg-bubble assistant">{streamingText}</div>
              ) : (
                <div className="typing-dots" aria-label="Genie is thinking">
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
          {suggestedChips.map((chip) => (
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
            placeholder="Ask Genie: e.g., Find veg South Indian food under ₹400..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={streaming}
          />
          <button className="btn btn-primary" type="submit" disabled={streaming || !input.trim()}>
            <Send size={15} /> Send
          </button>
        </form>
      </div>
    </div>
  )
}
