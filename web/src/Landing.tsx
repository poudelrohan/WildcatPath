import { useState } from 'react'
import { motion } from 'motion/react'
import { signIn } from './auth'

export function Wordmark() {
  return (
    <span className="wordmark">
      <span className="wordmark-blaze" aria-hidden="true" />
      WildcatPath
    </span>
  )
}

// One orchestrated moment: the headline, then the example answer, settle in.
const rise = {
  hidden: { opacity: 0, y: 10 },
  shown: (i: number) => ({ opacity: 1, y: 0, transition: { delay: 0.08 * i, duration: 0.45, ease: [0.22, 1, 0.36, 1] as const } }),
}

export function Landing({ error }: { error: string }) {
  const [busy, setBusy] = useState(false)
  return (
    <main className="landing">
      <header className="landing-top">
        <Wordmark />
      </header>
      <section className="landing-body">
        <motion.h1 variants={rise} initial="hidden" animate="shown" custom={0}>
          Questions about <span className="nowrap">B-CU</span>, answered from the university’s own pages.
        </motion.h1>
        <motion.p className="lede" variants={rise} initial="hidden" animate="shown" custom={1}>
          Ask about deadlines, tuition, financial aid and campus services. Every answer links to the
          cookman.edu page it came from, so you can check it. Tell it your major and year, and it
          remembers.
        </motion.p>
        <motion.div className="example" aria-hidden="true" variants={rise} initial="hidden" animate="shown" custom={2}>
          <p className="example-q">When does add/drop end for Spring 2027?</p>
          <p className="example-a">
            Add/drop for Spring 2027 ends on January 13<span className="marker">1</span>.
          </p>
          <p className="example-src">
            <span className="marker">1</span> Official 2026–2027 Academic Calendar (PDF), cookman.edu
          </p>
        </motion.div>
        <motion.div variants={rise} initial="hidden" animate="shown" custom={3}>
          <button className="primary" disabled={busy} onClick={() => { setBusy(true); signIn() }}>
            {busy ? 'Opening Google…' : 'Sign in with Google'}
          </button>
          {error && <p className="error" role="alert">{error}</p>}
          <p className="fine">
            Any Google account works. You can ask 30 questions a day. Your chats and what you tell
            WildcatPath about yourself are saved to your account, and you can delete them any time.
          </p>
        </motion.div>
      </section>
      <footer className="disclaimer">
        WildcatPath is a student project. It is not run by or affiliated with Bethune-Cookman
        University. Answers can be wrong or out of date: confirm anything important with the office
        the answer names.
      </footer>
    </main>
  )
}
