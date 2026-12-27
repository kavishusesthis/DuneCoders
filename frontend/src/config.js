// Names, colours and assumed figures in one place, so the team can change them easily.

// One grid cell is drawn as 100 m. The grid file gives no real scale, so this is our choice.
export const CELL_M = 100

export const CHARACTERS = [
  { id: 'nasrin', key: '1', name: 'Nasrin', role: 'Scout', job: 'Walks safe routes', color: '#f2c14e', shape: 'triangle' },
  { id: 'kel', key: '2', name: 'Kel', role: 'Crawler chief', job: 'Harvests spice', color: '#f08a24', shape: 'square' },
  { id: 'imara', key: '3', name: 'Imara', role: 'Water keeper', job: 'Shares out water', color: '#5cc8d7', shape: 'drop' },
  { id: 'osric', key: '4', name: 'Osric', role: 'Auditor', job: 'Checks the records', color: '#b9c7ff', shape: 'diamond' },
  { id: 'viper', key: '5', name: 'The Viper', role: 'Saboteur', job: 'Lies and steals', color: '#d46bff', shape: 'broken' },
  { id: 'command', key: '0', name: 'Command', role: 'Satellite view', job: 'Sees the whole planet', color: '#f2e8d9', shape: 'ring' },
]
export const characterById = Object.fromEntries(CHARACTERS.map((c) => [c.id, c]))

// Assumed costs in litres. The backend does not provide these yet.
export const COSTS = {
  carryall: 500, // one lift, out or back
  thumper: 30,
  crawlerPerHour: 180,
  scoutPerHour: 4,
  crawlerLost: 9000,
  litresPerTonne: 2000, // what one tonne of spice trades for
  dig: 150,
}

// The water model's average error on its test set, from data/processed/water_model_metrics.json.
export const DEMAND_ERROR = 0.054

// Ways of walking. Regular steps are what attract a worm.
export const GAITS = {
  stride: { name: 'Stride', speed: 1.4, loud: 1.0, reg: 0.95 },
  sandwalk: { name: 'Sandwalk', speed: 0.6, loud: 0.6, reg: 0.15 },
  crawl: { name: 'Crawl', speed: 0.3, loud: 0.3, reg: 0.05 },
}

export const SORTIE_S = 90 * 60 // one working day on the sand, in seconds
export const TIME_SCALE = 20 // simulated seconds per real second at 1x
export const CREW = 6
