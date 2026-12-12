import { useState } from 'react'
import { X } from 'lucide-react'

export default function TagInput({
  tags,
  onChange,
  placeholder = 'Type a skill and press Enter',
  maxItems = 60,
  maxLength = 120,
}) {
  const [value, setValue] = useState('')
  const add = () => {
    const v = value.trim().slice(0, maxLength)
    if (v && tags.length < maxItems && !tags.some((t) => t.toLowerCase() === v.toLowerCase())) {
      onChange([...tags, v])
    }
    setValue('')
  }
  return (
    <div className="tags">
      {tags.map((t) => (
        <span key={t} className="chip">
          {t}
          <button type="button" aria-label={`Remove ${t}`} onClick={() => onChange(tags.filter((x) => x !== t))}><X /></button>
        </span>
      ))}
      <input
        value={value}
        placeholder={placeholder}
        maxLength={maxLength}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ',') {
            e.preventDefault()
            add()
          } else if (e.key === 'Backspace' && !value && tags.length) onChange(tags.slice(0, -1))
        }}
        onBlur={add}
      />
    </div>
  )
}
