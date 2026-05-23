/**
 * Auth helpers for the Rezolv frontend.
 *
 * In dev mode, DevAutoAuthMiddleware auto-authenticates the user,
 * so calling POST /api/auth/login with no body returns the user's
 * tokens and mm_token.
 */

const api = (path, options = {}) =>
  fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  }).then((r) => {
    if (!r.ok) return r.json().then((e) => Promise.reject(e))
    return r.json()
  })

let cachedMmToken = null
let cachedUser = null

/**
 * Get the Mattermost token for the currently authenticated user.
 *
 * In dev mode, this calls POST /api/auth/login with no credentials,
 * which returns the auto-authenticated dev admin's tokens.
 *
 * The token is cached in memory so subsequent calls don't re-fetch.
 *
 * @returns {Promise<string|null>} The mm_token, or null if unavailable
 */
export async function getMattermostToken() {
  if (cachedMmToken) return cachedMmToken

  try {
    const data = await api("/auth/login", { method: "POST", body: "{}" })
    if (data.mm_token) {
      cachedMmToken = data.mm_token
      cachedUser = data.user
      return data.mm_token
    }
  } catch (err) {
    console.warn("[Auth] Failed to get Mattermost token:", err)
  }

  return null
}

/**
 * Get the cached user info from the last login.
 * @returns {object|null}
 */
export function getCachedUser() {
  return cachedUser
}

/**
 * Clear cached auth data (e.g., on logout).
 */
export function clearAuthCache() {
  cachedMmToken = null
  cachedUser = null
}

/**
 * Store the mm_token from a PAX login response.
 * @param {string} token
 */
export function setPaxMmToken(token) {
  cachedMmToken = token
}
