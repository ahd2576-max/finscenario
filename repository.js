// The UI uses this boundary for data access. Swap these methods for API calls when adding shared storage.
const repository = (() => {
  const key = 'finscenario:demo:v1'
  const empty = () => ({ saved: [], read: [], votes: {}, posts: [], helpful: [], closed: {} })
  let current = empty()
  let storageAvailable = true
  try { current = { ...current, ...JSON.parse(localStorage.getItem(key) || '{}') } } catch {}
  return {
    edition: () => edition,
    activity: () => current,
    update(change) {
      if (storageAvailable) {
        try { current = { ...empty(), ...JSON.parse(localStorage.getItem(key) || '{}') } } catch {}
      }
      change(current)
      try {
        localStorage.setItem(key, JSON.stringify(current))
        storageAvailable = true
      } catch {
        storageAvailable = false
      }
      return storageAvailable
    }
  }
})()
