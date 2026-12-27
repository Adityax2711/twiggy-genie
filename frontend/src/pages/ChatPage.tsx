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
import {
  ChatRecommendationCards,
  extractCardsFromToolCalls,
  type ChatRecCard,
} from '../components/ChatRecommendationCards'
import { ChatMessageContent } from '../components/ChatMessageContent'
import type { Cart, ConversationMessage, ConversationSummary, UserProfile } from '../types/api'
import { getDietLabel } from '../utils/cuisineVisuals'

interface ChatPageProps {
  token: string
  profile: UserProfile | null
  initialPrompt: string | null
  onConsumeInitialPrompt: () => void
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

export function ChatPage({
  token,
  profile,
  initialPrompt,
  onConsumeInitialPrompt,
  onSyncCommerceState,
  onCartUpdated,
  onViewMenu,
  onCompare,
  notify,
}: ChatPageProps) {
  const [threads, setThreads] = useState<ConversationSummary[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [cardsByMsgId, setCardsByMsgId] = useState<Record<string, ChatRecCard[]>>({})
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [liveTools, setLiveTools] = useState<LocalToolEvent[]>([])
  const endRef = useRef<HTMLDivElement | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  const city = profile?.city || 'Bengaluru'
  const suggestedChips = [
    `Find open ${getDietLabel(profile?.diet)} restaurants in ${city}`,
    `Suggest meals under ₹${profile?.default_budget || 500}`,
    'Show me the menu of R001',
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
    setCardsByMsgId({})
    setStreamingText('')
    setLiveTools([])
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
    setCardsByMsgId({})
    setStreamingText('')
    setLiveTools([])
    window.setTimeout(() => textareaRef.current?.focus(), 0)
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

  const stopStreaming = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setStreaming(false)
    setStreamingText('')
    setLiveTools([])
  }

  const sendMessage = async (textToSend: string) => {
    const trimmed = textToSend.trim()
    if (!trimmed || streaming) return

    const controller = new AbortController()
    abortRef.current = controller
    const timeoutId = window.setTimeout(() => {
      controller.abort()
    }, 60000)

    const optimisticUser: ConversationMessage = {
      id: `local-user-${Date.now()}`,
      role: 'user',
      content: trimmed,
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, optimisticUser])
    setInput('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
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
            const msgId = `local-assistant-${Date.now()}`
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
        controller.signal,
      )
      await loadThreads()
      if (shouldSyncCommerce) {
        onSyncCommerceState()
      }
    } catch (err) {
      const errMsg =
        err instanceof DOMException && err.name === 'AbortError'
          ? 'Response stopped. You can send another message anytime.'
          : err instanceof Error
            ? err.message
            : 'I could not reach Genie right now. Please try sending again.'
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
    } finally {
      window.clearTimeout(timeoutId)
      abortRef.current = null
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
        <button
          className="btn btn-accent btn-sm btn-pill"
          onClick={startNewChat}
          disabled={streaming}
        >
          <MessageSquarePlus size={15} /> New Chat
        </button>

        <div className="chat-history-list">
          {threads.length === 0 ? (
            <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', padding: '8px 4px' }}>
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
                  className="icon-btn"
                  style={{ width: 28, height: 28, border: 'none' }}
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
            background: 'var(--surface)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div className="hero-ai-icon">
              <Sparkles size={18} />
            </div>
            <div>
              <h2 style={{ fontSize: '1.02rem' }}>Twiggy Genie Assistant</h2>
              <p style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                Live MCP tools · Respects your {getDietLabel(profile?.diet)} diet & allergens
              </p>
            </div>
          </div>
          <span className="pill pill-accent">Live SSE</span>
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
                className="hero-ai-icon"
                style={{ width: 58, height: 58, borderRadius: 18 }}
              >
                <Sparkles size={26} />
              </div>
              <h3 style={{ fontSize: '1.12rem' }}>Hi! I’m Twiggy Genie</h3>
              <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                Type anything below in English or Hinglish. I’ll search real kitchens, check
                allergens, remember our conversation, preview server totals, and only place an order
                once you explicitly confirm.
              </p>
              <div className="welcome-chips-wrap">
                <span className="welcome-chips-label">Optional quick starters</span>
                <div className="prompt-chips welcome">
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
              </div>
            </div>
          )}

          {messages.map((m) => {
            const recCards =
              m.role === 'assistant'
                ? cardsByMsgId[m.id] || extractCardsFromToolCalls(m.tool_calls, 4)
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
                        <CheckCircle2 size={12} /> {TOOL_LABELS[tc.tool] || tc.tool}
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
                    onViewMenu={onViewMenu}
                    onCompare={onCompare}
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
                <div className="msg-bubble assistant">
                  <ChatMessageContent text={streamingText} />
                </div>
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

        <form className="chat-composer" onSubmit={handleSubmit}>
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 4 }}>
            <textarea
              ref={textareaRef}
              className="input chat-textarea"
              rows={1}
              maxLength={4000}
              aria-label="Message Twiggy Genie"
              placeholder="Ask anything — cravings, diet, allergies, budget, Hinglish, or compare dishes..."
              value={input}
              onChange={(e) => {
                setInput(e.target.value)
                e.target.style.height = 'auto'
                e.target.style.height = `${Math.min(e.target.scrollHeight, 130)}px`
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  if (!streaming && input.trim()) {
                    sendMessage(input)
                  }
                }
              }}
            />
            {input.length > 3500 && (
              <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', alignSelf: 'flex-end' }}>
                {input.length} / 4000
              </span>
            )}
          </div>
          {streaming ? (
            <button
              className="btn btn-danger-soft btn-pill"
              type="button"
              onClick={stopStreaming}
            >
              Stop
            </button>
          ) : (
            <button
              className="btn btn-primary btn-pill"
              type="submit"
              disabled={!input.trim()}
            >
              <Send size={15} /> Send
            </button>
          )}
        </form>
      </div>
    </div>
  )
}
