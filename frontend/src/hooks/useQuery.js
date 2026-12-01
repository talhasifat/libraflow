import { useEffect, useState } from 'react'
import { useAuth } from '../context/Auth.jsx'

export function useQuery(load, key, interval = 0) {
  const { request } = useAuth()
  const [version, setVersion] = useState(0)
  const [state, setState] = useState({ pending: true })
  useEffect(() => {
    let timer
    const controller = new AbortController()
    setState({ pending: true })
    async function run() {
      try {
        const value = await load(request, controller.signal)
        if (!controller.signal.aborted) setState({ pending: false, value })
      } catch (error) {
        if (!controller.signal.aborted) setState(previous => ({ pending: false, value: previous.value, error }))
      } finally {
        if (interval && !controller.signal.aborted) timer = setTimeout(run, interval)
      }
    }
    void run()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
    // The key identifies all inputs used by load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, request, version, interval])

  return { ...state, refresh: () => setVersion(v => v + 1) }
}
