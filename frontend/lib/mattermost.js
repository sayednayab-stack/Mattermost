/**
 * Mattermost WebSocket Client
 *
 * Connects to Mattermost's WebSocket API for real-time message delivery.
 * The MM user token (mm_token) is obtained from Django on login.
 *
 * Usage:
 *   import { connectMattermost, disconnectMattermost } from '@/lib/mattermost'
 *
 *   connectMattermost(mmToken, {
 *     onMessage: (post) => { ... },
 *     onStatusChange: (status) => { ... },
 *   })
 *
 *   // Cleanup
 *   disconnectMattermost()
 */

const MM_URL = process.env.NEXT_PUBLIC_MM_URL || "http://localhost:8065"

let ws = null
let reconnectTimer = null
let messageHandler = null
let statusHandler = null
let currentToken = null
let reconnectAttempts = 0
const MAX_RECONNECT_ATTEMPTS = 10
const RECONNECT_DELAY_MS = 3000

function getWsUrl() {
  return MM_URL.replace("http://", "ws://").replace("https://", "wss://") + "/api/v4/websocket"
}

/**
 * Connect to Mattermost WebSocket.
 *
 * @param {string} mmToken - Mattermost personal access token
 * @param {object} handlers
 * @param {function} handlers.onMessage - Called when a new message is received
 * @param {function} handlers.onStatusChange - Called when connection status changes
 */
export function connectMattermost(mmToken, { onMessage, onStatusChange } = {}) {
  // Clean up any existing connection
  disconnectMattermost()

  if (!mmToken) {
    console.warn("[Mattermost WS] No token provided — WebSocket disabled")
    onStatusChange?.("disconnected")
    return
  }

  currentToken = mmToken
  messageHandler = onMessage
  statusHandler = onStatusChange
  reconnectAttempts = 0

  createConnection()
}

function createConnection() {
  if (!currentToken) return

  const wsUrl = getWsUrl()
  console.log(`[Mattermost WS] Connecting to ${wsUrl}...`)

  try {
    ws = new WebSocket(wsUrl)
  } catch (err) {
    console.error("[Mattermost WS] Failed to create WebSocket:", err)
    scheduleReconnect()
    return
  }

  ws.onopen = () => {
    console.log("[Mattermost WS] Connection opened")

    // Send authentication challenge
    ws.send(
      JSON.stringify({
        seq: 1,
        action: "authentication_challenge",
        data: { token: currentToken },
      })
    )
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)

      // Handle authentication success
      if (data.event === "hello") {
        console.log("[Mattermost WS] Authenticated successfully")
        reconnectAttempts = 0
        statusHandler?.("connected")
        return
      }

      // Handle new post
      if (data.event === "posted" && data.data && data.data.post) {
        const post = JSON.parse(data.data.post)
        const senderName = data.data.sender_name || "Unknown"

        messageHandler?.({
          id: post.id,
          channel_id: post.channel_id,
          user_id: post.user_id,
          message: post.message,
          create_at: post.create_at,
          sender_name: senderName,
          props: post.props || {},
        })
        return
      }

      // Handle other events (status changes, typing, etc.)
      if (data.event === "status_change" || data.event === "typing") {
        // Could be handled later for typing indicators
        return
      }
    } catch (err) {
      console.warn("[Mattermost WS] Failed to parse message:", err)
    }
  }

  ws.onerror = (err) => {
    console.error("[Mattermost WS] Error:", err)
  }

  ws.onclose = (event) => {
    console.log(`[Mattermost WS] Disconnected (code: ${event.code})`)
    statusHandler?.("disconnected")

    // Don't reconnect if intentionally closed
    if (event.code === 1000 || event.code === 1001) return

    scheduleReconnect()
  }
}

function scheduleReconnect() {
  if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
    console.warn("[Mattermost WS] Max reconnect attempts reached — giving up")
    return
  }

  reconnectAttempts++
  const delay = RECONNECT_DELAY_MS * Math.min(reconnectAttempts, 5)
  console.log(`[Mattermost WS] Reconnecting in ${delay}ms (attempt ${reconnectAttempts})`)

  reconnectTimer = setTimeout(() => {
    createConnection()
  }, delay)
}

/**
 * Disconnect from Mattermost WebSocket and clean up.
 */
export function disconnectMattermost() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }

  if (ws) {
    // Close with normal status code to prevent reconnect
    ws.close(1000, "Clean disconnect")
    ws = null
  }

  currentToken = null
  messageHandler = null
  statusHandler = null
  reconnectAttempts = 0
}

/**
 * Send a typing indicator to a channel.
 * @param {string} channelId
 */
export function sendTypingIndicator(channelId) {
  if (!ws || ws.readyState !== WebSocket.OPEN) return

  ws.send(
    JSON.stringify({
      action: "user_typing",
      data: { channel_id: channelId },
    })
  )
}

/**
 * Get the current connection state.
 * @returns {'connected' | 'disconnected' | 'connecting'}
 */
export function getConnectionStatus() {
  if (!ws) return "disconnected"
  if (ws.readyState === WebSocket.OPEN) return "connected"
  if (ws.readyState === WebSocket.CONNECTING) return "connecting"
  return "disconnected"
}
