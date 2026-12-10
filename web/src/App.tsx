import { useEffect, useState } from 'react'
import StartScreen, { type StartChoice } from './StartScreen.tsx'
import Editor from './Editor.tsx'

function readProjectFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get('proyecto')
}

export default function App() {
  const [projectId, setProjectId] = useState<string | null>(readProjectFromUrl)
  const [choice, setChoice] = useState<StartChoice | null>(null)

  useEffect(() => {
    const onPop = () => setProjectId(readProjectFromUrl())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const open = (id: string, startChoice: StartChoice | null) => {
    setChoice(startChoice)
    setProjectId(id)
    window.history.pushState(null, '', `?proyecto=${encodeURIComponent(id)}`)
  }

  const close = () => {
    setProjectId(null)
    setChoice(null)
    window.history.pushState(null, '', window.location.pathname)
  }

  if (!projectId) return <StartScreen onOpen={open} />
  return <Editor key={projectId} projectId={projectId} startChoice={choice} onClose={close} />
}
