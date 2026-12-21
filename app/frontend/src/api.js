async function request(path) {
  const response = await fetch(path, {
    headers: { Accept: 'application/json' },
    cache: 'no-store',
  })
  let body = null
  try {
    body = await response.json()
  } catch {
    body = null
  }
  if (!response.ok) {
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail : `HTTP ${response.status}`
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  return body
}

export const api = {
  live: () => request('/api/live'),
  freq: () => request('/api/freq'),
  assets: {
    map: () => request('/api/assets/de_map.json'),
    plants: () => request('/api/assets/plants.json'),
    centroids: () => request('/api/assets/state_centroids.json'),
  },
}
