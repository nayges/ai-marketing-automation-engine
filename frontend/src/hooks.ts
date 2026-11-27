import { useCallback, useEffect, useState } from 'react'

const ACTOR_KEY = 'marketing_actor'
export function useActor(defaultName: string): [string, (v: string) => void] {
  const [name, setName] = useState(() => localStorage.getItem(`${ACTOR_KEY}:${defaultName}`) ?? defaultName)
  return [name, (v: string) => { setName(v); localStorage.setItem(`${ACTOR_KEY}:${defaultName}`, v) }]
}

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(fn, deps)
  const reload = useCallback(async () => {
    setLoading(true)
    try { setData(await load()); setError('') } catch (e) { setError((e as Error).message) } finally { setLoading(false) }
  }, [load])
  useEffect(() => { reload() }, [reload])
  return { data, error, loading, reload, setData }
}
