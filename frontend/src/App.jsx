import { useState } from 'react'
import {
  Search,
  Sparkles,
  Users,
  FileText,
  Download,
  ExternalLink,
  CheckCircle2,
  Loader2,
  Link2,
  ShieldCheck,
  MapPin,
  Building2,
  MessageSquare,
} from 'lucide-react'

const WORKFLOW_STAGES = [
  '1. Phrase Input',
  '2. Post Discovery',
  '3. Commenter Extraction',
  '4. AI Analysis',
  '5. Ranking',
  '6. Results',
]

// Use VITE_API_URL in production, or Vite dev proxy ('') locally
const API_BASE = import.meta.env.VITE_API_URL || ''

function getScoreStyle(score) {
  if (score >= 70) return 'bg-emerald-50 text-emerald-700 border-emerald-200'
  if (score >= 45) return 'bg-amber-50 text-amber-700 border-amber-200'
  return 'bg-slate-100 text-slate-600 border-slate-200'
}

export default function App() {
  const [phrase, setPhrase] = useState('K12 B2B Sales')
  const [mode, setMode] = useState('auto')
  const [manualUrlsText, setManualUrlsText] = useState('')
  const [minScore, setMinScore] = useState(0)

  const [loading, setLoading] = useState(false)
  const [activeStage, setActiveStage] = useState(0)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  async function handleRunDiscovery(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    setActiveStage(1)

    // Animate stage indicator smoothly while backend runs
    const stageTimer = setInterval(() => {
      setActiveStage((prev) => (prev < 5 ? prev + 1 : prev))
    }, 5000)

    try {
      const manualUrls = manualUrlsText
        .split('\n')
        .map((u) => u.trim())
        .filter(Boolean)

      const response = await fetch(`${API_BASE}/api/discover`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          phrase: phrase.trim() || 'K12 B2B Sales',
          mode,
          manual_post_urls: mode === 'manual_urls' ? manualUrls : [],
        }),
      })

      const data = await response.json()
      if (!response.ok) {
        throw new Error(data.detail || 'Discovery pipeline failed')
      }

      setResult(data)
      setActiveStage(6)
    } catch (err) {
      setError(err.message || 'Could not connect to backend server.')
      setActiveStage(0)
    } finally {
      clearInterval(stageTimer)
      setLoading(false)
    }
  }

  function handleDownloadJson() {
    if (!result) return
    const blob = new Blob([JSON.stringify(result, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `edxso_${result.phrase.toLowerCase().replace(/\s+/g, '_')}.json`
    link.click()
    URL.revokeObjectURL(url)
  }

  async function handleDownloadCsv() {
    if (!result) return
    const response = await fetch(`${API_BASE}/api/export/csv`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(result),
    })
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `edxso_${result.phrase.toLowerCase().replace(/\s+/g, '_')}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  const filteredCommenters = result
    ? result.ranked_commenters.filter((c) => c.relevance_score >= minScore)
    : []

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Navbar */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">
                EDXSO School Influencer Discovery
              </h1>
              <p className="text-xs text-slate-500">
                AI-powered 6-stage pipeline from topic phrase to ranked school-ecosystem leads
              </p>
            </div>
          </div>
          <span className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 sm:inline-flex">
            <ShieldCheck className="h-3.5 w-3.5" />
            Compliant No-Scraping Access
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
        {/* Stage 1: Search & Mode Selection Card */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <form onSubmit={handleRunDiscovery} className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1">
                <label className="mb-1.5 block text-sm font-semibold text-slate-700">
                  Topic Search Phrase
                </label>
                <div className="relative">
                  <Search className="pointer-events-none absolute top-3 left-3.5 h-4 w-4 text-slate-400" />
                  <input
                    type="text"
                    value={phrase}
                    onChange={(e) => setPhrase(e.target.value)}
                    placeholder='e.g. "K12 B2B Sales"'
                    className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pr-4 pl-10 text-sm focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-sm font-semibold text-slate-700">
                  Data Source Mode
                </label>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 focus:outline-none sm:w-56"
                >
                  <option value="auto">Live Discovery (Serper + Apify)</option>
                  <option value="manual_urls">Supplied LinkedIn Post URLs</option>
                  <option value="demo">Demo Dataset (Instant)</option>
                </select>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Running Pipeline...
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    Discover Influencers
                  </>
                )}
              </button>
            </div>

            {mode === 'manual_urls' && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Paste up to 5 public LinkedIn Post URLs (one per line):
                </label>
                <textarea
                  rows={3}
                  value={manualUrlsText}
                  onChange={(e) => setManualUrlsText(e.target.value)}
                  placeholder="https://www.linkedin.com/posts/..."
                  className="w-full rounded-xl border border-slate-300 p-3 text-xs focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 focus:outline-none"
                />
              </div>
            )}

            {/* Quick Suggested Phrases */}
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span>Try high-engagement phrases:</span>
              {['K12 B2B Sales', 'CBSE School Principal', 'EdTech School Sales'].map((sample) => (
                <button
                  key={sample}
                  type="button"
                  onClick={() => setPhrase(sample)}
                  className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                >
                  {sample}
                </button>
              ))}
            </div>
          </form>

          {/* 6-Stage Progress Stepper */}
          <div className="mt-5 grid grid-cols-2 gap-2 border-t border-slate-100 pt-4 sm:grid-cols-6">
            {WORKFLOW_STAGES.map((stageName, idx) => {
              const stageNum = idx + 1
              const isDone = activeStage >= stageNum && !loading
              const isCurrent = loading && activeStage === stageNum
              const isPassed = activeStage > stageNum

              return (
                <div
                  key={stageName}
                  className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-2 text-xs font-medium transition ${
                    isDone || isPassed
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : isCurrent
                      ? 'border-indigo-300 bg-indigo-50 text-indigo-700'
                      : 'border-slate-200 bg-slate-50 text-slate-500'
                  }`}
                >
                  {isDone || isPassed ? (
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  ) : isCurrent ? (
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
                  ) : (
                    <span className="h-2 w-2 shrink-0 rounded-full bg-slate-300" />
                  )}
                  <span className="truncate">{stageName}</span>
                </div>
              )
            })}
          </div>

          {error && (
            <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </div>
          )}
        </section>

        {/* Results Section */}
        {result && (
          <>
            {/* Summary & Export Bar */}
            <section className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                    Phrase: &ldquo;{result.phrase}&rdquo;
                  </span>
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
                    {result.data_source}
                  </span>
                </div>
                <p className="text-sm text-slate-600">
                  Discovered <strong>{result.posts.length} posts</strong> and extracted{' '}
                  <strong>{result.total_unique_commenters} unique deduplicated commenters</strong>.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  onClick={handleDownloadCsv}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export CSV
                </button>
                <button
                  onClick={handleDownloadJson}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export JSON
                </button>
              </div>
            </section>

            {/* Stage 2: 5 Discovered LinkedIn Posts */}
            <section className="space-y-3">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-indigo-600" />
                <h2 className="text-base font-bold text-slate-900">
                  Stage 2: Discovered LinkedIn Posts ({result.posts.length})
                </h2>
              </div>

              <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {result.posts.map((post, idx) => (
                  <a
                    key={post.post_url}
                    href={post.post_url}
                    target="_blank"
                    rel="noreferrer"
                    className="group flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-indigo-300 hover:shadow-md"
                  >
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">
                          Post #{idx + 1}
                        </span>
                        <span className="text-xs text-slate-400">{post.date}</span>
                      </div>
                      <h3 className="text-sm font-bold text-slate-900 group-hover:text-indigo-600">
                        {post.author}
                      </h3>
                      <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-slate-600">
                        {post.snippet}
                      </p>
                    </div>

                    <div className="mt-3 flex items-center gap-1 text-xs font-semibold text-indigo-600">
                      Open LinkedIn Post
                      <ExternalLink className="h-3 w-3" />
                    </div>
                  </a>
                ))}
              </div>
            </section>

            {/* Stage 4 & 5: Ranked Commenters */}
            <section className="space-y-3">
              <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                <div className="flex items-center gap-2">
                  <Users className="h-4 w-4 text-indigo-600" />
                  <h2 className="text-base font-bold text-slate-900">
                    Stage 5: AI-Ranked School Ecosystem Commenters ({filteredCommenters.length})
                  </h2>
                </div>

                <div className="flex items-center gap-2 text-xs text-slate-600">
                  <span>Min Score Filter:</span>
                  <select
                    value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value))}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
                  >
                    <option value={0}>Show All ({result.ranked_commenters.length})</option>
                    <option value={45}>Relevant Only (45+)</option>
                    <option value={65}>High Priority (65+)</option>
                  </select>
                </div>
              </div>

              <div className="space-y-3">
                {filteredCommenters.length === 0 && (
                  <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-800">
                    <strong>0 public commenters found</strong> on these 5 posts (either they have no comments yet, or their comments are restricted). Try a high-engagement phrase like{' '}
                    <button
                      type="button"
                      onClick={() => setPhrase('K12 B2B Sales')}
                      className="font-semibold underline"
                    >
                      &ldquo;K12 B2B Sales&rdquo;
                    </button>{' '}
                    or switch to <strong>Demo Dataset</strong>.
                  </div>
                )}

                {filteredCommenters.map((person, index) => (
                  <div
                    key={person.profile_url}
                    className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300"
                  >
                    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                      {/* Left: Identity & Indicators */}
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-bold text-slate-400">
                            #{index + 1}
                          </span>
                          <a
                            href={person.profile_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 text-base font-bold text-slate-900 hover:text-indigo-600"
                          >
                            {person.name}
                            <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
                          </a>
                        </div>

                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                          <span className="inline-flex items-center gap-1">
                            <Building2 className="h-3.5 w-3.5 text-slate-400" />
                            {person.current_role}
                            {person.organisation !== 'Not specified' &&
                              ` @ ${person.organisation}`}
                          </span>
                          {person.location !== 'Not specified' && (
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="h-3.5 w-3.5 text-slate-400" />
                              {person.location}
                            </span>
                          )}
                        </div>

                        {/* School-Ecosystem Indicators */}
                        {person.school_ecosystem_indicators.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {person.school_ecosystem_indicators.map((tag) => (
                              <span
                                key={tag}
                                className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700"
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* Right: Hybrid Score Breakdown */}
                      <div className="flex shrink-0 flex-col items-start sm:items-end">
                        <div
                          className={`rounded-xl border px-3.5 py-1.5 text-sm font-bold ${getScoreStyle(
                            person.relevance_score
                          )}`}
                        >
                          {person.relevance_score} / 100
                        </div>
                        <span className="mt-1 text-[11px] text-slate-400">
                          Emb: {person.embedding_score} · LLM: {person.llm_score}
                        </span>
                      </div>
                    </div>

                    {/* AI Explanation */}
                    <p className="mt-3 rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs leading-relaxed text-slate-700">
                      <strong className="text-slate-900">Why Match: </strong>
                      {person.explanation}
                    </p>

                    {/* Commenter's Actual Comment(s) */}
                    {(person.all_comments?.length > 0 || person.sample_comment) && (
                      <div className="mt-2.5 rounded-xl border border-indigo-100 bg-indigo-50/50 px-3.5 py-2.5">
                        <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-indigo-800">
                          <MessageSquare className="h-3.5 w-3.5" />
                          Comment(s) on Post
                        </div>
                        <ul className="space-y-1 text-xs text-slate-700">
                          {(person.all_comments?.length > 0
                            ? person.all_comments
                            : [person.sample_comment]
                          ).map((cmt, idx) => (
                            <li key={idx} className="leading-relaxed">
                              &ldquo;{cmt}&rdquo;
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {/* Traceability Footer */}
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 font-medium text-slate-600">
                          <Link2 className="h-3.5 w-3.5" />
                          Commented on:
                        </span>
                        {person.commented_post_urls.map((postUrl, i) => (
                          <a
                            key={postUrl}
                            href={postUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="rounded-md bg-slate-100 px-2 py-0.5 font-medium text-indigo-600 hover:underline"
                          >
                            Post Link #{i + 1}
                          </a>
                        ))}
                      </div>

                      <a
                        href={person.profile_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-semibold text-indigo-600 hover:underline"
                      >
                        View Full LinkedIn Profile
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  )
}
