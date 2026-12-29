import { STORM_STATUS, VISIBILITY, percent, stormLevel, worst } from './helpers'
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

function Sandworm({ frame, source, playing, onPlay }) {
  if (!frame) return <p className="row-note">Loading sandworm data…</p>
  const { worm } = frame
  return (
    <>
      {source === 'saved' && (
        <p className="example-note">Saved run of the sandworm model. The backend did not send sandworm data.</p>
      )}
      {frame.alerts.slice(0, 3).map((text) => (
        <p key={text.split(' of ')[1] || text} className="alert">
          {text}
        </p>
      ))}
      <Facts
        rows={[
          ['Status', worm ? 'Activity detected' : 'No activity'],
          ['Activity probability', percent(frame.probability)],
          ...(worm
            ? [
                ['Highest sensor risk', frame.risk],
                ['Estimated location', `${worm.x.toFixed(1)}, ${worm.y.toFixed(1)}`],
                ['Moving', worm.direction || 'Measuring'],
                ['Speed', worm.speed === null ? 'Measuring' : `${worm.speed.toFixed(2)} cells/s`],
                ...(worm.next ? [['Predicted next', `${worm.next.x.toFixed(1)}, ${worm.next.y.toFixed(1)}`]] : []),
              ]
            : []),
          [source === 'step' ? 'Simulation time' : 'Event time', `${frame.time.toFixed(0)} s`],
        ]}
      />
      {frame.zones.length > 0 && (
        <>
          <h4>Distance to spice zones</h4>
          <Facts
            rows={frame.zones.map((z) => [
              z.name,
              `${z.distance.toFixed(0)} ${z.distance.toFixed(0) === '1' ? 'cell' : 'cells'}, ${z.risk.toLowerCase()}${z.risk === 'Safe' ? '' : ' risk'}`,
            ])}
          />
        </>
      )}
      <button className="plain-button" onClick={onPlay}>
        {playing ? 'Pause sandworm' : 'Play sandworm'}
      </button>
    </>
  )
}

export default function ThreatPanel({ data, sandworm, selectedId, onSelect }) {
  const { weather } = data
  const storm = stormLevel(weather.storm)
  const zones = [...data.zones].sort((a, b) => b.storm - a.storm)
  const highZones = zones.filter((z) => stormLevel(z.storm) === 'High')
  // The sandworm counts by how close it is to a spice zone, not by the loudest sensor.
  const overall = worst(storm, ...(sandworm.frame?.zones || []).map((z) => z.risk))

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
      <Sandworm {...sandworm} />
    </div>
  )
}
