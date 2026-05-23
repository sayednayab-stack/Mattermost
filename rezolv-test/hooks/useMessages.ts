/**
 * useMessages — React hook for chat messages
 *
 * Handles:
 * - Loading message history from Django REST API
 * - Connecting to Mattermost WebSocket for live messages
 * - Optimistic UI updates (show immediately, confirm via WS)
 * - Connection status tracking
 * - Graceful cleanup on unmount
 *
 * Usage:
 *   const { messages, connected, loading, sendMessage } = useMessages(channelId)
 */

import { useEffect, useState, useCallback, useRef } from 'react'
import { connectMattermost, disconnectMattermost, type ConnectionStatus } from '@/lib/mattermost'
import api from '@/lib/api'

export interface ChatMessage {
  id: string
  text: string
  sender: {
    name: string
    role?: string | null
    company?: string | null
  }
  timestamp: string
  source?: string
  pending?: boolean
  failed?: boolean
}

interface UseMessagesReturn {
  messages: ChatMessage[]
  connected: boolean
  loading: boolean
  sending: boolean
  sendMessage: (text: string, eventId: string) => Promise<void>
  refreshMessages: () => Promise<void>
}

export function useMessages(channelId: string | null): UseMessagesReturn {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const channelIdRef = useRef(channelId)
  channelIdRef.current = channelId

  // ── Load message history from Django API ──
  const refreshMessages = useCallback(async () => {
    if (!channelId) return
    setLoading(true)
    try {
      const res = await api.get(`/api/messages/${channelId}`)
      setMessages(res.data.messages || [])
    } catch {
      setMessages([])
    } finally {
      setLoading(false)
    }
  }, [channelId])

  // Load history when channel changes
  useEffect(() => {
    refreshMessages()
  }, [refreshMessages])

  // ── Connect to Mattermost WebSocket for live messages ──
  useEffect(() => {
    if (!channelId) return

    // Get Mattermost token from stored user data
    const userStr = localStorage.getItem('user')
    const paxStr = localStorage.getItem('pax_session')
    let mmToken: string | null = null

    if (userStr) {
      const user = JSON.parse(userStr)
      mmToken = user.mm_token || null
    }

    // For PAX users, check if there's a mm_token in localStorage
    if (!mmToken) {
      mmToken = localStorage.getItem('mm_token')
    }

    // If no token, fall back to polling (no live updates)
    if (!mmToken) {
      console.log('No Mattermost token available — using polling for messages')
      const pollInterval = setInterval(() => {
        if (channelIdRef.current) {
          api.get(`/api/messages/${channelIdRef.current}`)
            .then(res => {
              if (res.data.messages) setMessages(res.data.messages)
            })
            .catch(() => {})
        }
      }, 5000)

      return () => clearInterval(pollInterval)
    }

    const handleMessage = (post: any) => {
      // Only handle messages for the active channel
      if (post.channel_id !== channelIdRef.current) return

      const timestamp = post.create_at
        ? new Date(post.create_at).toLocaleTimeString()
        : new Date().toLocaleTimeString()

      const newMessage: ChatMessage = {
        id: post.id,
        text: post.message,
        sender: {
          name: post.sender_name || 'Unknown',
          role: post.props?.role || null,
          company: post.props?.company || null,
        },
        timestamp,
        source: post.props?.source || 'APP',
      }

      setMessages(prev => {
        // Remove any optimistic message with matching text
        const filtered = prev.filter(m => {
          if (m.pending && m.text === post.message) return false
          return true
        })
        // Don't add duplicates
        if (filtered.some(m => m.id === post.id)) return filtered
        return [...filtered, newMessage]
      })
    }

    const handleStatus = (status: ConnectionStatus) => {
      setConnected(status === 'connected')
    }

    const cleanup = connectMattermost(mmToken, handleMessage, handleStatus)

    return () => {
      cleanup()
    }
  }, [channelId])

  // ── Send message ──
  const sendMessage = useCallback(async (text: string, eventId: string) => {
    if (!channelId || !text.trim()) return

    setSending(true)

    // Optimistic update — show message immediately
    const optimisticId = `optimistic-${Date.now()}`
    const optimisticMsg: ChatMessage = {
      id: optimisticId,
      text,
      sender: { name: 'You' },
      timestamp: new Date().toLocaleTimeString(),
      pending: true,
    }

    setMessages(prev => [...prev, optimisticMsg])

    try {
      await api.post('/api/messages/send', {
        channel_id: channelId,
        message: text,
        event_id: eventId,
      })
      // The WebSocket will deliver the confirmed message.
      // Our handleMessage callback removes the optimistic one
      // when the confirmed message arrives with matching text.
      // If WebSocket isn't connected, fall back to refreshing.
      if (connected) {
        // Remove optimistic after 3s as safety net
        setTimeout(() => {
          setMessages(prev => prev.filter(m => m.id !== optimisticId))
        }, 3000)
      } else {
        // No WebSocket — refresh full history
        const res = await api.get(`/api/messages/${channelId}`)
        setMessages(res.data.messages || [])
      }
    } catch (err: any) {
      console.error('Failed to send message:', err)
      // Mark optimistic message as failed
      setMessages(prev =>
        prev.map(m =>
          m.id === optimisticId ? { ...m, failed: true, pending: false } : m
        )
      )
    } finally {
      setSending(false)
    }
  }, [channelId, connected])

  return {
    messages,
    connected,
    loading,
    sending,
    sendMessage,
    refreshMessages,
  }
}
