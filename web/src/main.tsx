import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

async function start() {
  // Dev only: a fake API for checking screens (src/dev/mockApi.ts). import.meta.env.DEV
  // is false in production builds, so this whole branch and the file are left out.
  if (import.meta.env.DEV && sessionStorage.getItem('wildcatpath:mock')) {
    const { installMockApi } = await import('./dev/mockApi')
    installMockApi()
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}

start()
