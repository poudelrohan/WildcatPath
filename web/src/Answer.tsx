// One answer: markdown text with [n] citations drawn as markers, then its sources.
import Markdown from 'react-markdown'
import type { Source } from './api'

// "[1]", "[2][3]" and "[1, 4]" all become marker links: [1](#cite-1)
function linkCitations(text: string): string {
  // A no-break space before a marker keeps it on the same line as the word it cites.
  return text.replace(/[ \t]*\[(\d+(?:\s*,\s*\d+)*)\](?!\()/g, (_, nums: string) =>
    '\u00a0' +
    nums
      .split(',')
      .map((n) => `[${n.trim()}](#cite-${n.trim()})`)
      .join(''),
  )
}

function shortUrl(url: string): string {
  try {
    const { hostname, pathname } = new URL(url)
    return decodeURIComponent(hostname.replace(/^www\./, '') + pathname)
      .replace(/\/$/, '')
      .replace(/\.html$/, '')
  } catch {
    return url
  }
}

export function Answer({ text, sources }: { text: string; sources: Source[] }) {
  const urlFor = new Map(sources.map((s) => [String(s.number), s.url]))

  return (
    <div className="answer">
      <div className="answer-text">
        <Markdown
          components={{
            a({ href = '', children }) {
              const cited = href.match(/^#cite-(\d+)$/)
              if (cited) {
                const url = urlFor.get(cited[1])
                if (!url) return null // the model cited a number we don't have
                return (
                  <a className="marker" href={url} target="_blank" rel="noopener noreferrer"
                     aria-label={`Source ${cited[1]}: ${shortUrl(url)}`} title={shortUrl(url)}>
                    {cited[1]}
                  </a>
                )
              }
              return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
            },
          }}
        >
          {linkCitations(text)}
        </Markdown>
      </div>
      {sources.length > 0 && (
        <ol className="sources" aria-label="Sources">
          {sources.map((s) => (
            <li key={s.number}>
              <span className="marker" aria-hidden="true">{s.number}</span>
              <a href={s.url} target="_blank" rel="noopener noreferrer">{shortUrl(s.url)}</a>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
