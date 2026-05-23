/**
 * useMessages — React hook for live message delivery.
 *
 * Combines:
 * 1. Initial message history load from GET /api/messages/{channelId}
 * 2. WebSocket live delivery from Mattermost
 * 3. Send message via POST /api/messages/send
 *
 * Usage:
 *   const { messages, connected, loading, sendMessage } = useMessages(channelId, mmToken)
 *
 * If mmToken is provided, messages arrive in real-time via WebSocket.
 * If not, messages only load on the initial fetch (static mode).
 */

import { useState, useEffect, useCallback, useRef } from "react"
import { connectMattermost, disconnectMattermost } from "@/lib/mattermost"

const api = (path, options = {}) =>
  fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  }).then((r) => {
    if (!r.ok) return r.json().then((e) => Promise.reject(e))
    return r.json()
  })

/**
 * Format a Mattermost timestamp (milliseconds since epoch) to ISO string.
 */
function formatTimestamp(createAt) {
  if (!createAt) return new Date().toISOString()
  return new Date(createAt).toISOString()
}

/**
 * @param {string} channelId - The Mattermost channel ID to watch
 * @param {string|null} mmToken - Mattermost token for WebSocket (null = no live)
 * @param {object} options
 * @param {string} options.eventId - Event ID for sending messages
 * @returns {{ messages, connected, loading, sending, sendMessage }}
 */
export default function useMessages(channelId, mmToken, { eventId } = {}) {
  const [messages, setMessages] = useState([])
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const prevChannelId = useRef(null)
  const activeChannelRef = useRef(channelId)

  // Keep ref in sync with the current channelId
  useEffect(() => {
    activeChannelRef.current = channelId
  }, [channelId])

  // ── Load message history when channelId changes ──
  const loadHistory = useCallback(async (chId) => {
    if (!chId) return

    setLoading(true)
    try {
      const data = await api(`/messages/${encodeURIComponent(chId)}`)
      setMessages(data.messages ?? [])
    } catch {
      // If the channel doesn't exist in Mattermost, fall back to empty
      setMessages([])
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    if (!channelId) {
      setMessages([])
      return
    }

    // Load history for new channel
    loadHistory(channelId)
    prevChannelId.current = channelId
  }, [channelId, loadHistory])

  // ── WebSocket: connect when channelId or mmToken changes ──
  useEffect(() => {
    if (!mmToken || !channelId) {
      setConnected(false)
      return
    }

    connectMattermost(mmToken, {
      onMessage: (post) => {
        // Only process messages for the currently active channel
        if (post.channel_id !== activeChannelRef.current) return

        setMessages((prev) => {
          // Avoid duplicates
          const exists = prev.some((m) => m.id === post.id)
          if (exists) return prev

          // If the last message in the list is an optimistic (pending) one,
          // replace it with the confirmed message from Mattermost.
          const lastMsg = prev[prev.length - 1]
          if (lastMsg?.pending) {
            return [
              ...prev.slice(0, -1),
              {
                id: post.id,
                text: post.message,
                sender: { name: post.sender_name, role: null, company: null },
                timestamp: formatTimestamp(post.create_at),
                pending: false,
              },
            ]
          }

          // Otherwise, add as a new message
          return [
            ...prev,
            {
              id: post.id,
              text: post.message,
              sender: { name: post.sender_name, role: null, company: null },
              timestamp: formatTimestamp(post.create_at),
              pending: false,
            },
          ]
        })
      },
      onStatusChange: (status) => {
        setConnected(status === "connected")
      },
    })

    return () => {
      disconnectMattermost()
    }
  }, [channelId, mmToken])

  // ── Send message ──
  const sendMessage = useCallback(
    async (text) => {
      if (!text.trim() || !channelId || !eventId) return

      setSending(true)

      // Optimistic message
      const optimisticId = `pending-${Date.now()}`
      const optimisticMsg = {
        id: optimisticId,
        text: text.trim(),
        sender: { name: "You", role: null, company: null },
        timestamp: new Date().toISOString(),
        pending: true,
      }

      setMessages((prev) => [...prev, optimisticMsg])

      try {
        await api("/messages/send", {
          method: "POST",
          body: JSON.stringify({
            channel_id: channelId,
            message: text.trim(),
            event_id: eventId,
          }),
        })
        // WebSocket will deliver the confirmed message
        // and the optimistic message gets replaced in onMessage
      } catch (err) {
        // Mark as failed
        console.warn("[useMessages] Failed to send:", err)
        setMessages((prev) =>
          prev.map((m) => (m.id === optimisticId ? { ...m, failed: true, pending: false } : m))
        )
      }

      setSending(false)
    },
    [channelId, eventId]
  )

  return { messages, connected, loading, sending, sendMessage }
}
