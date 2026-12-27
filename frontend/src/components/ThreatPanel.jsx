import { STORM_STATUS, VISIBILITY, compass, percent, stormLevel, worst } from './helpers'
import { Bar } from './Bar'

function Facts({ rows }) {
  return (
    <dl className="facts">
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function ThreatPanel({ data, example, onExample, selectedId, onSelect }) {
  const { weather, sandworm } = data
  const storm = stormLevel(weather.storm)
  const zones = [...data.zones].sort((a, b) => b.storm - a.storm)
  const highZones = zones.filter((z) => stormLevel(z.storm) === 'High')
  // An example must not change the real threat level.
  const overall = sandworm && !example ? worst(storm, sandworm.risk) : storm

  return (
    <div className="threats">
      <p className={`threat-level ${overall.toLowerCase()}`}>
        Overall threat: <strong>{overall}</strong>
      </p>

      {highZones.length > 0 && (
        <p className="alert">
          High storm risk at {highZones.map((z) => z.name).join(', ')}. Keep crews and equipment sheltered.
        </p>
      )}

      <h3>Sandstorm</h3>
      <Facts
        rows={[
          ['Status', STORM_STATUS[storm]],
          ['Average intensity', percent(weather.storm)],
          ['Visibility', VISIBILITY[storm]],
          ['Wind', `${weather.windKmh.toFixed(0)} km/h from ${weather.windFrom}`],
        ]}
      />
      <ul className="list">
        {zones.map((z) => (
          <li key={z.id}>
            <button className="row" aria-pressed={selectedId === z.id} onClick={() => onSelect(z.id)}>
              <span className="row-top">
                <span>{z.name}</span>
                <strong>
                  {stormLevel(z.storm)} ({percent(z.storm)})
                </strong>
              </span>
              <Bar value={z.storm} kind={`storm-${stormLevel(z.storm).toLowerCase()}`} />
            </button>
          </li>
        ))}
      </ul>

      <h3>Sandworm</h3>
      {example && (
        <p className="example-note">Example only. These values are made up to show the display. They are not a prediction.</p>
      )}
      {sandworm ? (
        <>
          {sandworm.alerts.map((text) => (
            <p key={text} className="alert">
              {text}
            </p>
          ))}
          <Facts
            rows={[
              ['Activity probability', percent(sandworm.probability)],
              ['Risk level', sandworm.risk],
              ['Estimated location', `${sandworm.x.toFixed(0)}, ${sandworm.y.toFixed(0)}`],
              ['Moving towards', compass(sandworm.heading)],
              ...(sandworm.speed === null ? [] : [['Speed', `${sandworm.speed.toFixed(1)} cells/min`]]),
              ...(sandworm.next ? [['Predicted next', `${sandworm.next.x.toFixed(0)}, ${sandworm.next.y.toFixed(0)}`]] : []),
            ]}
          />
        </>
      ) : (
        <p className="row-note">No sandworm data from the backend.</p>
      )}
      {(example || !sandworm) && (
        <button className="plain-button" onClick={onExample}>
          {example ? 'Hide example' : 'Show example'}
        </button>
      )}
    </div>
  )
}
