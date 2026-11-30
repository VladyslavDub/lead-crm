import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { apiGet } from '../api/client'
import type { Source, Stage, User } from '../api/types'

interface Meta {
  stages: Stage[]
  sources: Source[]
  team: User[]
  stageBySlug: Record<string, Stage>
}

const empty: Meta = { stages: [], sources: [], team: [], stageBySlug: {} }
const MetaContext = createContext<Meta>(empty)

/** Reference data used everywhere: pipeline stages, lead sources, team members. */
export function MetaProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta>(empty)

  useEffect(() => {
    Promise.all([
      apiGet<Stage[]>('/stages/'),
      apiGet<Source[]>('/sources/'),
      apiGet<User[]>('/team/'),
    ]).then(([stages, sources, team]) =>
      setMeta({
        stages,
        sources,
        team,
        stageBySlug: Object.fromEntries(stages.map((s) => [s.slug, s])),
      }),
    )
  }, [])

  return <MetaContext.Provider value={meta}>{children}</MetaContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export const useMeta = () => useContext(MetaContext)
