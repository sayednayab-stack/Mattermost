/**
 * Mattermost WebSocket Client
 *
 * Connects to Mattermost WebSocket for live message delivery.
 * No user ever connects to Mattermost UI directly — all messaging
 * flows through this WebSocket bridge.
 *
 * Flow:
 *   1. Django provides mm_token on login
 *   2. Next.js connects to ws://host:8065/api/v4/websocket
 *   3. Sends authentication_challenge with mm_token
 *   4. Receives "posted" events for live messages
 *   5. Auto-reconnects on disconnect
 */

export interface MMPost {
  id: string
  channel_id: string
  user_id: string
  message: string
  create_at: number
  sender_name?: string
  props?: Record<string, any>
}

export type ConnectionStatus = 'connecting' | 'connected' | 'disconnected'

type MessageHandler = (post: MMPost) => void
type StatusHandler = (status: ConnectionStatus) => void
type TypingHandler = (data: { channel_id: string; user_id: string }) => void

const MM_URL = process.env.NEXT_PUBLIC_MM_URL || 'http://localhost:8065'

let ws: WebSocket | null = null
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let pingTimer: ReturnType<typeof setInterval> | null = null
let currentMmToken: string | null = null
let messageHandler: MessageHandler | null = null
let statusHandler: StatusHandler | null = null
let typingHandler: TypingHandler | null = null
let reconnectAttempts = 0
const MAX_RECONNECT_ATTEMPTS = 10
const RECONNECT_BASE_DELAY = 1000
const PING_INTERVAL = 30000

/**
 * Connect to Mattermost WebSocket and authenticate.
 *
 * @param mmToken - Personal access token from Django login
 * @param onMessage - Callback for new message posts
 * @param onStatusChange - Callback for connection status changes
 * @param onTyping - Optional callback for typing indicators
 * @returns Cleanup function
 */
export function connectMattermost(
  mmToken: string,
  onMessage: MessageHandler,
  onStatusChange?: StatusHandler,
  onTyping?: TypingHandler
): () => void {
  // Store references for reconnects
  currentMmToken = mmToken
  messageHandler = onMessage
  statusHandler = onStatusChange || null
  typingHandler = onTyping || null

  const connect = () => {
    // Clean up any existing connection
    cleanupWebSocket()

    const wsUrl = MM_URL
      .replace('http://', 'ws://')
      .replace('https://', 'wss://')

    onStatusChange?.('connecting')

    try {
      ws = new WebSocket(`${wsUrl}/api/v4/websocket`)
    } catch (err) {
      console.error('Mattermost WebSocket creation failed:', err)
      scheduleReconnect()
      return
    }

    ws.onopen = () => {
      reconnectAttempts = 0
      onStatusChange?.('connected')

      // Send authentication challenge
      ws?.send(JSON.stringify({
        seq: 1,
        action: 'authentication_challenge',
        data: { token: mmToken },
      }))

      // Start ping interval to keep connection alive
      if (pingTimer) clearInterval(pingTimer)
      pingTimer = setInterval(() => {
        if (ws?.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({
            seq: Date.now(),
            action: 'ping',
          }))
        }
      }, PING_INTERVAL)
    }

    ws.onmessage = (event: MessageEvent) => {
      try {
        const data = JSON.parse(event.data)

        // Handle authentication response
        if (data.event === 'hello') {
          console.log('Mattermost WebSocket authenticated')
          return
        }

        // Handle new message
        if (data.event === 'posted') {
          const rawPost = JSON.parse(data.data.post)
          const post: MMPost = {
            id: rawPost.id,
            channel_id: rawPost.channel_id,
            user_id: rawPost.user_id,
            message: rawPost.message,
            create_at: rawPost.create_at,
            sender_name: data.data.sender_name,
            props: rawPost.props,
          }
          messageHandler?.(post)
          return
        }

        // Handle typing indicators
        if (data.event === 'typing') {
          typingHandler?.({
            channel_id: data.data.channel_id,
            user_id: data.data.user_id,
          })
          return
        }

        // Handle status changes
        if (data.event === 'status_change') {
          // Could track user online/offline status
          return
        }

        // Handle pong response
        if (data.event === 'pong') {
          return
        }
      } catch (err) {
        console.error('Mattermost WebSocket message parse error:', err)
      }
    }

    ws.onerror = (error: Event) => {
      console.error('Mattermost WebSocket error:', error)
    }

    ws.onclose = (event: CloseEvent) => {
      onStatusChange?.('disconnected')
      if (pingTimer) clearInterval(pingTimer)

      // Code 1000 = Normal Closure (intentional exit)
      // Any other code (1001 Going Away, 1006 Abnormal, etc.)
      // could be a transient error or server restart — reconnect
      if (event.code === 1000) return

      scheduleReconnect()
    }
  }

  const scheduleReconnect = () => {
    if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
      console.error('Mattermost WebSocket max reconnection attempts reached')
      return
    }

    const delay = Math.min(
      RECONNECT_BASE_DELAY * Math.pow(2, reconnectAttempts),
      30000
    )
    reconnectAttempts++

    console.log(
      `Mattermost WebSocket reconnecting in ${delay}ms ` +
      `(attempt ${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS})`
    )

    reconnectTimer = setTimeout(connect, delay)
  }

  connect()

  // Return cleanup function
  return () => {
    cleanupWebSocket()
    currentMmToken = null
    messageHandler = null
    statusHandler = null
    typingHandler = null
  }
}

/**
 * Send typing indicator to a channel.
 */
export function sendTypingIndicator(channelId: string) {
  if (ws?.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({
      action: 'user_typing',
      data: { channel_id: channelId },
    }))
  }
}

/**
 * Disconnect from Mattermost WebSocket.
 */
export function disconnectMattermost() {
  cleanupWebSocket()
  currentMmToken = null
  messageHandler = null
  statusHandler = null
  typingHandler = null
}

function cleanupWebSocket() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (pingTimer) {
    clearInterval(pingTimer)
    pingTimer = null
  }
  if (ws) {
    ws.onclose = null // Prevent reconnect on intentional close
    ws.close(1000, 'Client disconnect')
    ws = null
  }
}

/**
 * Check if the WebSocket is currently connected.
 */
export function isConnected(): boolean {
  return ws?.readyState === WebSocket.OPEN
}
