import { SCENARIOS, scenarioName } from '../scene/looks'
import { percent, stormLevel } from './helpers'

// Scenario buttons and the current conditions, shown on top of the map.
export default function ScenarioPanel({ data, chosen, loading, onChoose }) {
  const { weather } = data
  return (
    <section className="scenario" aria-label="Scenario">
      <div className="scenario-buttons">
        {SCENARIOS.map((s) => (
          <button key={s.id} aria-pressed={chosen === s.id} disabled={loading} onClick={() => onChoose(s.id)}>
            {s.name}
          </button>
        ))}
      </div>
      <dl className="conditions" aria-label={`Average conditions: ${scenarioName(data.scenario)}`}>
        <div>
          <dt>Temperature</dt>
          <dd>{weather.temperature.toFixed(0)}°C</dd>
        </div>
        <div>
          <dt>Wind</dt>
          <dd>
            {weather.windKmh.toFixed(0)} km/h from {weather.windFrom}
          </dd>
        </div>
        <div>
          <dt>Moisture</dt>
          <dd>{weather.moisture.toFixed(0)}%</dd>
        </div>
        <div>
          <dt>Storm intensity</dt>
          <dd>
            {percent(weather.storm)}, {stormLevel(weather.storm).toLowerCase()}
          </dd>
        </div>
      </dl>
    </section>
  )
}
