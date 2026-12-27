import DOMPurify from 'dompurify'
import { Marked } from 'marked'

const markedInstance = new Marked({
  gfm: true,
  breaks: true,
})

markedInstance.use({
  renderer: {
    link({ href, title, text }) {
      const safeHref = href || '#'
      const titleAttr = title ? ` title="${title.replace(/"/g, '&quot;')}"` : ''
      return `<a href="${safeHref}"${titleAttr} target="_blank" rel="noopener noreferrer">${text}</a>`
    },
  },
})

/**
 * Gently closes trailing unclosed bold/code markers during live token streaming
 * so partial tokens render smoothly without flashing raw `**` or backticks.
 */
function stabilizeStreamingMarkdown(text, isStreaming) {
  if (!text || !isStreaming) return text || ''
  let out = text

  const fenceCount = (out.match(/```/g) || []).length
  if (fenceCount % 2 === 1) {
    return `${out}\n\`\`\``
  }

  const lastNewline = out.lastIndexOf('\n')
  const tail = lastNewline >= 0 ? out.slice(lastNewline + 1) : out

  const inlineTicks = (tail.match(/(?<!`)`(?!`)/g) || []).length
  if (inlineTicks % 2 === 1) {
    out += '`'
  }

  const boldCount = (tail.match(/\*\*/g) || []).length
  if (boldCount % 2 === 1 && !tail.endsWith('*')) {
    out += '**'
  }

  return out
}

export function renderMarkdownHtml(rawText, isStreaming = false) {
  if (!rawText) return ''
  const prepared = stabilizeStreamingMarkdown(String(rawText), isStreaming)
  const rawHtml = markedInstance.parse(prepared)
  const wrappedTables = String(rawHtml)
    .replace(/<table>/g, '<div class="prose-table-wrap"><table>')
    .replace(/<\/table>/g, '</table></div>')

  return DOMPurify.sanitize(wrappedTables, {
    USE_PROFILES: { html: true },
    ADD_ATTR: ['target', 'rel'],
  })
}
