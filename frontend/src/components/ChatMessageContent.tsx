import type { ReactNode } from 'react'

function renderInline(text: string): ReactNode[] {
  const tokens: ReactNode[] = []
  // Safe JSX-only parser for **bold**, *italic*, and `code` (no dangerouslySetInnerHTML).
  const pattern = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)/g
  let lastIndex = 0
  let match: RegExpExecArray | null
  let key = 0

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(text.slice(lastIndex, match.index))
    }
    const raw = match[0]
    if (raw.startsWith('**') && raw.endsWith('**')) {
      tokens.push(<strong key={`b-${key++}`}>{raw.slice(2, -2)}</strong>)
    } else if (raw.startsWith('*') && raw.endsWith('*')) {
      tokens.push(<em key={`i-${key++}`}>{raw.slice(1, -1)}</em>)
    } else if (raw.startsWith('`') && raw.endsWith('`')) {
      tokens.push(
        <code key={`c-${key++}`} className="chat-inline-code">
          {raw.slice(1, -1)}
        </code>,
      )
    }
    lastIndex = pattern.lastIndex
  }
  if (lastIndex < text.length) {
    tokens.push(text.slice(lastIndex))
  }
  return tokens
}

function isTableRow(line: string): boolean {
  const trimmed = line.trim()
  return trimmed.startsWith('|') && trimmed.endsWith('|') && trimmed.split('|').length >= 3
}

function isSeparatorRow(line: string): boolean {
  const cells = line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((c) => c.trim())
  return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c))
}

function splitTableCells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((c) => c.trim())
}

function normalizeTableRow(headers: string[], rawRow: string[]): string[] {
  // Handle LLM output that merges first two columns with a dash, e.g.
  // "| **Aloo Paratha** – *Dosa Cafe 21* | ₹92 | 4.9 | 2 | 12 min |" under 6 headers.
  if (rawRow.length === headers.length - 1 && rawRow.length >= 2) {
    const first = rawRow[0]
    const splitMatch = first.match(/^(.*?)\s+[–—-]\s+(.*)$/)
    if (splitMatch && splitMatch[1].trim() && splitMatch[2].trim()) {
      return [splitMatch[1].trim(), splitMatch[2].trim(), ...rawRow.slice(1)]
    }
  }
  return rawRow
}

function isNumericLike(cell: string): boolean {
  const plain = cell.replace(/\*\*/g, '').replace(/[₹★,\s]/g, '')
  return /^\d+(\.\d+)?$/.test(plain)
}

export function ChatMessageContent({ text }: { text: string }) {
  const lines = text.split(/\r?\n/)
  const blocks: ReactNode[] = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]

    // Markdown table block (header + separator + 0+ body rows)
    if (isTableRow(line) && i + 1 < lines.length && isSeparatorRow(lines[i + 1])) {
      const headers = splitTableCells(line)
      i += 2
      const bodyRows: string[][] = []
      while (i < lines.length && isTableRow(lines[i])) {
        bodyRows.push(normalizeTableRow(headers, splitTableCells(lines[i])))
        i++
      }
      blocks.push(
        <div key={`tbl-${key++}`} className="chat-md-table-wrap">
          <table className="chat-md-table">
            <thead>
              <tr>
                {headers.map((h, ci) => (
                  <th key={`th-${ci}`}>{renderInline(h)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((row, ri) => (
                <tr key={`tr-${ri}`}>
                  {headers.map((_, ci) => {
                    const cell = row[ci] ?? ''
                    return (
                      <td
                        key={`td-${ci}`}
                        className={isNumericLike(cell) || ci === 0 ? 'nowrap' : undefined}
                      >
                        {renderInline(cell)}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    // Unordered list block
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, ''))
        i++
      }
      blocks.push(
        <ul key={`ul-${key++}`} className="chat-md-list">
          {items.map((item, idx) => (
            <li key={`li-${idx}`}>{renderInline(item)}</li>
          ))}
        </ul>,
      )
      continue
    }

    // Ordered list block
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''))
        i++
      }
      blocks.push(
        <ol key={`ol-${key++}`} className="chat-md-list">
          {items.map((item, idx) => (
            <li key={`oli-${idx}`}>{renderInline(item)}</li>
          ))}
        </ol>,
      )
      continue
    }

    // Blank line spacer
    if (!line.trim()) {
      i++
      continue
    }

    // Heading line (### / ## / #)
    const headingMatch = line.match(/^#{1,4}\s+(.*)$/)
    if (headingMatch) {
      blocks.push(
        <div key={`h-${key++}`} className="chat-md-heading">
          {renderInline(headingMatch[1])}
        </div>,
      )
      i++
      continue
    }

    // Regular paragraph line
    const paraLines: string[] = [line]
    i++
    while (
      i < lines.length &&
      lines[i].trim() &&
      !isTableRow(lines[i]) &&
      !/^\s*[-*•]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i]) &&
      !/^#{1,4}\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i])
      i++
    }
    blocks.push(
      <p key={`p-${key++}`} className="chat-md-para">
        {paraLines.map((pl, pi) => (
          <span key={`pl-${pi}`}>
            {pi > 0 && <br />}
            {renderInline(pl)}
          </span>
        ))}
      </p>,
    )
  }

  return <div className="chat-md-content">{blocks}</div>
}
