export function Bar({ value, kind }) {
  const width = Math.round(Math.max(0, Math.min(1, value)) * 100)
  return (
    <span className="bar">
      <span className={`bar-fill ${kind}`} style={{ width: `${width}%` }} />
    </span>
  )
}
